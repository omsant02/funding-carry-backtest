"""Client for Hyperliquid's public info API (read-only, no keys needed)."""

import time

import requests

API_URL = "https://api.hyperliquid.xyz/info"


def _post_info(payload, max_retries=5):
    """Send one request to the info endpoint, waiting and retrying if rate limited."""
    for attempt in range(max_retries):
        response = requests.post(API_URL, json=payload, timeout=30)

        if response.status_code == 429:  # too many requests
            wait_s = 5 * (attempt + 1)
            print(f"rate limited, waiting {wait_s}s")
            time.sleep(wait_s)
            continue

        response.raise_for_status()
        return response.json()

    raise RuntimeError("Rate limit: retries exhausted")


def fetch_funding_history(coin, start_ms, end_ms, pause_s=2.5):
    """Download all funding records for one coin between two timestamps.

    The API returns a limited number of records per call, so we page forward:
    each new request starts just after the last record we received.
    """
    rows = []
    cursor = start_ms
    pages = 0

    while cursor < end_ms:
        page = _post_info(
            {
                "type": "fundingHistory",
                "coin": coin,
                "startTime": cursor,
                "endTime": end_ms,
            }
        )

        if not page:
            break

        rows.extend(page)
        pages += 1
        if pages % 10 == 0:
            print(f"{coin}: {len(rows)} rows so far")  # progress

        last_time = page[-1]["time"]
        if last_time < cursor:
            break  # safety: no forward progress

        cursor = last_time + 1
        time.sleep(pause_s)  # stay inside the rate limit

    return rows