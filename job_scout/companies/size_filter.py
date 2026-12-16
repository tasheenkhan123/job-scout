"""Drop big companies: a hand-written blocklist first, then an LLM size estimate.

The LLM gives a NUMBER (estimated employees); our code turns it into small/mid/large
using thresholds from sources.toml. So the cutoff is our decision, not the model's.
"""

import openai
from pydantic import BaseModel, ValidationError

from job_scout import llm
from job_scout.companies import settings
from job_scout.companies.models import Company, Size
from job_scout.companies.normalize import domain_of

PROMPT = """For each company below, give your best rough estimate of its total number of employees
worldwide (a single number; order of magnitude is enough, e.g. 30, 300, 3000).
Use null ONLY if you have never heard of the company at all.

Companies (website: name):
{lines}

Reply with a JSON object mapping each website to a number or null, like:
{{"employees": {{"example.com": 120, "unknown-firm.in": null}}}}"""

BATCH_SIZE = 40  # companies per LLM call: fewer calls, but a reply too long gets cut off


class SizeReply(BaseModel):
    employees: dict[str, object]  # values parsed one by one below, so one odd value can't fail the batch


def _to_int(value: object) -> int | None:
    """120 -> 120, "~1,500" -> 1500, "unknown"/None -> None."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, str):
        digits = "".join(ch for ch in value if ch.isdigit())
        return int(digits) if digits else None
    return None


def is_blocked(company: Company, blocklist: list[str]) -> bool:
    """True if the domain is on the list, or is a subdomain of one (careers.infosys.com)."""
    d = company.domain
    return any(d == b or d.endswith("." + b) for b in blocklist)


def size_from_employees(n: int | None, cfg: dict) -> Size:
    if n is None:
        return "unknown"
    if n < cfg["small_below"]:
        return "small"
    if n < cfg["mid_below"]:
        return "mid"
    return "large"


def estimate_sizes(companies: list[Company]) -> list[Company]:
    """Return copies of the companies with `size` filled in from an LLM estimate."""
    cfg = settings.load()["filter"]
    out: list[Company] = []
    for i in range(0, len(companies), BATCH_SIZE):
        batch = companies[i : i + BATCH_SIZE]
        lines = "\n".join(f"- {c.domain}: {c.name}" for c in batch)
        try:
            reply = SizeReply.model_validate(llm.ask_json(PROMPT.format(lines=lines), max_tokens=8000))
            # Normalise the keys too: the model may write "www.Foo.com" for "foo.com".
            estimates = {domain_of(k) or k: _to_int(v) for k, v in reply.employees.items()}
        except (ValidationError, ValueError, RuntimeError, openai.APIError) as e:
            # If sizing fails we keep everyone as "unknown" rather than losing the whole batch.
            # openai.APIError covers a dropped connection: before, that one error crashed the whole search
            # AFTER the sources and site checks were done, so 11 minutes of work were thrown away unsaved.
            print(f"  [size] estimate failed for a batch ({type(e).__name__}); marking as unknown")
            estimates = {}
        for c in batch:
            out.append(c.model_copy(update={"size": size_from_employees(estimates.get(c.domain), cfg)}))
    return out
