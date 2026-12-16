"""The one place that talks to the LLM. Everything else calls `ask()`.

We use the `openai` library, but NOT necessarily OpenAI's servers: Groq, Gemini and
Ollama all accept the same request format, so `LLM_BASE_URL` in .env decides who
answers. Swapping provider is a settings change; swapping the library touches only
this file.

Rate limits (Phase 2a). Two layers, like driving:
  1. THROTTLE = prevention. Keep to the speed limit: a sliding-window limiter spaces
     calls so we stay under requests/minute and tokens/minute.
  2. RETRY WITH EXPONENTIAL BACKOFF = recovery. If we still get "429 Too Many Requests"
     (or a network blip / server error), wait and try again, longer each time.
"""

import json
import random
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from functools import lru_cache

import httpx  # the HTTP library the openai client is built on (installed with it)
import openai
from openai import OpenAI

from job_scout import config

# Errors worth retrying: they are about *timing*, so the same request can succeed later.
# NOT retried: 400 bad request, 401 bad key, 413 request too large... retrying the exact
# same request would fail the exact same way.
RETRYABLE = (
    openai.RateLimitError,  # 429: too many requests/tokens right now
    openai.APIConnectionError,  # network problem (includes APITimeoutError)
    openai.InternalServerError,  # 5xx: the provider's own problem
)

class DailyLimit(RuntimeError):
    """The provider wants us to wait much longer than a minute: the daily quota is used up.
    Its own class (Phase 4) so a batch can STOP instead of marking every later company as failed.
    Still a RuntimeError, so older `except RuntimeError` code keeps working."""


# If the provider says "come back in more than this", it's a daily limit, not a
# per-minute one: fail fast with a clear message instead of sleeping for hours.
MAX_WAIT_SECONDS = 120


class RateLimiter:
    """Sliding-window limiter: remembers (time, tokens) for every call in the last 60 s.

    Before a call, `wait_for_room()` sleeps until one more request, of about this many
    tokens, fits under both per-minute limits. After the call, `record()` stores the
    REAL token count the provider reported (our estimate only covers the prompt;
    the reply's size is unknown until it arrives).
    """

    WINDOW = 60.0  # seconds

    def __init__(self, max_requests: int, max_tokens: int):
        self.max_requests = max_requests
        self.max_tokens = max_tokens
        self.calls: deque[tuple[float, int]] = deque()  # (monotonic time, tokens), oldest first
        self.lock = threading.Lock()  # safe if several threads call ask() at once

    def _drop_old(self, now: float) -> None:
        while self.calls and now - self.calls[0][0] >= self.WINDOW:
            self.calls.popleft()

    def wait_for_room(self, estimated_tokens: int) -> None:
        # A single prompt bigger than the whole budget can never "fit"; cap it so we
        # wait for an empty window and let the provider decide (413 is a clear error).
        estimated_tokens = min(estimated_tokens, self.max_tokens)
        while True:
            with self.lock:
                now = time.monotonic()
                self._drop_old(now)
                used = sum(tokens for _, tokens in self.calls)
                if len(self.calls) < self.max_requests and used + estimated_tokens <= self.max_tokens:
                    # Reserve a slot now (0 tokens; record() adds the real count) so two
                    # threads can't both squeeze into the same gap.
                    self.calls.append((now, 0))
                    return
                # Sleep until the oldest call leaves the window, then check again.
                sleep_for = self.WINDOW - (now - self.calls[0][0]) + 0.1
            print(f"  [llm] pacing: waiting {sleep_for:.0f}s for the per-minute limit", file=sys.stderr)
            time.sleep(sleep_for)  # sleep OUTSIDE the lock so other threads aren't blocked

    def record(self, tokens: int) -> None:
        with self.lock:
            # Replace the most recent 0-token reservation with the real usage.
            for i in range(len(self.calls) - 1, -1, -1):
                t, tok = self.calls[i]
                if tok == 0:
                    self.calls[i] = (t, tokens)
                    return
            self.calls.append((time.monotonic(), tokens))


_limiter = RateLimiter(config.LLM_MAX_REQUESTS_PER_MIN, config.LLM_MAX_TOKENS_PER_MIN)


@dataclass
class Usage:
    """Running totals for this process (Phase 2b: to compare pipeline vs agent fairly).
    Read it before and after a piece of work; the difference is what that work cost."""

    calls: int = 0  # successful LLM requests
    tokens: int = 0  # prompt + reply tokens, as reported by the provider
    prompt_tokens: int = 0  # Phase 4: split in/out, because paid pricing charges them differently
    completion_tokens: int = 0  # the reply, INCLUDING gpt-oss's hidden "thinking" tokens


usage = Usage()


def wait_until_idle() -> None:
    """Sleep until every recent call has left the 60 s window, so the next piece of work
    starts with the full per-minute budget (compare.py: fair timing for 2a vs 2b)."""
    with _limiter.lock:
        last = _limiter.calls[-1][0] if _limiter.calls else None
    if last is not None:
        time.sleep(max(0.0, RateLimiter.WINDOW - (time.monotonic() - last)))


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    """Create the client once, on first use, and reuse it (it keeps a connection pool).

    Created lazily (not at import time) so a missing setting gives our clear error
    message from `check_llm_settings()` instead of a library error.

    max_retries=0: the openai library silently retries twice by default. We do our own
    retries below, so we switch theirs off; otherwise each of our attempts could become
    three real requests.

    Two timeouts, not one: CONNECTING should take well under a second, so 10 s without a connection means the
    network is down; the ANSWER gets 60 s (Groq answers a 4,000-token reply in ~12 s, thinking included).
    Before (one 120 s limit for both): a dropped Wi-Fi cost 120 s per attempt x 6 attempts before we knew
    (measured: scripts/time_dead_network.py), and one stuck reply in a real search cost the full 120 s.
    """
    config.check_llm_settings()
    timeout = httpx.Timeout(60, connect=10)
    return OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, max_retries=0, timeout=timeout)


def estimate_tokens(messages: list[dict], extra: dict | None = None) -> int:
    """Rough rule of thumb: about 4 characters per token for English text.

    Counts the whole request as JSON, so agent messages (tool calls, tool results) and the
    tool descriptions themselves (`extra["tools"]`, sent again on EVERY step) are included.
    """
    chars = len(json.dumps(messages, ensure_ascii=False)) + len(json.dumps((extra or {}).get("tools", [])))
    return chars // 4 + 20


def _retry_after(error: Exception) -> float | None:
    """How long the provider asked us to wait (the Retry-After header), if it said."""
    response = getattr(error, "response", None)
    if response is None:
        return None
    try:
        return float(response.headers.get("retry-after"))
    except (TypeError, ValueError):
        return None


def _backoff_delay(attempt: int, error: Exception) -> float:
    """Exponential backoff with jitter: about 2, 4, 8, 16, 32 s (capped at 60), plus up to 1 s random.

    Jitter = a little randomness, so many clients that failed together don't all retry
    at the same instant and fail together again. If the provider told us exactly how
    long to wait, that beats our guess.
    """
    told = _retry_after(error)
    if told is not None:
        return told + random.uniform(0, 1)
    return min(60, 2**attempt) + random.uniform(0, 1)


def _create_with_retry(messages: list[dict], max_tokens: int, extra: dict):
    for attempt in range(1, config.LLM_MAX_ATTEMPTS + 1):
        _limiter.wait_for_room(estimate_tokens(messages, extra))
        try:
            response = _client().chat.completions.create(
                model=config.LLM_MODEL, messages=messages, max_tokens=max_tokens, **extra
            )
        except RETRYABLE as e:
            _limiter.record(0)  # the failed call still used a request slot
            delay = _backoff_delay(attempt, e)
            if attempt == config.LLM_MAX_ATTEMPTS:
                raise  # out of attempts: don't sleep after the last one, just fail
            if delay > MAX_WAIT_SECONDS:
                raise DailyLimit(
                    f"The LLM provider asked us to wait {delay / 60:.0f} minutes: probably a daily "
                    "limit. Try again later."
                ) from e
            print(
                f"  [llm] {type(e).__name__}; retry {attempt}/{config.LLM_MAX_ATTEMPTS - 1} in {delay:.0f}s",
                file=sys.stderr,
            )
            time.sleep(delay)
        else:
            tokens = response.usage.total_tokens if response.usage else estimate_tokens(messages, extra)
            _limiter.record(tokens)
            usage.calls += 1
            usage.tokens += tokens
            if response.usage:
                usage.prompt_tokens += response.usage.prompt_tokens or 0
                usage.completion_tokens += response.usage.completion_tokens or 0
            return response


class ReplyCutOff(RuntimeError):
    """The reply hit max_tokens. A RuntimeError, so 2a's `except RuntimeError` still catches it;
    its own class so the agent can retry a step without also swallowing the daily-limit error."""


def _check_finish(choice) -> None:
    """Always check *why* the model stopped before trusting the content."""
    if choice.finish_reason == "length":
        raise ReplyCutOff("Reply was cut off: raise max_tokens.")
    if choice.finish_reason == "content_filter":
        raise RuntimeError("The provider blocked this request or reply.")


def ask(prompt: str, system: str | None = None, max_tokens: int = 4000, json_mode: bool = False) -> str:
    """Send one prompt and return the model's text reply.

    json_mode=True asks the provider to guarantee the reply is a valid JSON *object*
    (the prompt must also mention JSON). Use `ask_json` to get it parsed.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    extra = {"response_format": {"type": "json_object"}} if json_mode else {}
    response = _create_with_retry(messages, max_tokens, extra)

    choice = response.choices[0]
    _check_finish(choice)
    return choice.message.content or ""


def chat(messages: list[dict], tools: list[dict], max_tokens: int = 1200, reasoning_effort: str | None = None):
    """One step of a tool-using conversation (Phase 2b agent). Returns the assistant message.

    NATIVE TOOL CALLING: we send `tools` (name + description + JSON Schema of the
    arguments) with the conversation. The model either replies normally, or returns
    `message.tool_calls`: [{id, function: {name, arguments: "<JSON string>"}}]. It never
    runs anything itself: OUR code runs the tool and sends the result back as a
    {"role": "tool", "tool_call_id": id, "content": ...} message on the next call.

    `messages` is the WHOLE conversation so far: the API remembers nothing between calls,
    so every step re-sends everything. That's why agent token use grows step by step.
    """
    extra: dict = {"tools": tools, "tool_choice": "auto"}
    if reasoning_effort:
        extra["reasoning_effort"] = reasoning_effort  # gpt-oss "thinks" first; "low" = fewer tokens
    response = _create_with_retry(messages, max_tokens, extra)
    choice = response.choices[0]
    _check_finish(choice)
    return choice.message


def ask_json(prompt: str, system: str | None = None, max_tokens: int = 4000) -> dict:
    """Like `ask`, but returns the reply parsed as a dict. Raises ValueError if it isn't JSON."""
    text = ask(prompt, system=system, max_tokens=max_tokens, json_mode=True).strip()
    # Belt and braces: some models still wrap JSON in ```json fences.
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    data = json.loads(text)  # json.JSONDecodeError is a subclass of ValueError
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object, got {type(data).__name__}")
    return data
