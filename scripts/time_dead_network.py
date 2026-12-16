"""How long does one LLM call take to FAIL when the network is down? Free: no request ever reaches the provider.

    PYTHONPATH=. LLM_BASE_URL=http://10.255.255.1/v1 LLM_MAX_ATTEMPTS=1 python scripts/time_dead_network.py

10.255.255.1 is a private address nothing answers on, so the connection just hangs, like a dropped Wi-Fi.
The seconds printed are the wait for ONE attempt; a real call makes up to LLM_MAX_ATTEMPTS of them plus backoff.
"""

import time

from job_scout import llm

t0 = time.monotonic()
try:
    llm.ask("hi", max_tokens=5)
except Exception as e:  # noqa: BLE001 (we expect it to fail; we only want the time)
    print(f"failed after {time.monotonic() - t0:.1f}s: {type(e).__name__}")
