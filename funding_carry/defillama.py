"""Small client for DefiLlama's yield history endpoint (free, no key).

Endpoint: https://yields.llama.fi/chart/{pool_id}
Pool ids were taken from the DefiLlama pages, read 28 Nov 2026.
"""
import time

import pandas as pd
import requests

CHART_URL = "https://yields.llama.fi/chart/{pool_id}"

POOLS = {
    # Hyperliquid's own USDC lending (Earn). DefiLlama history starts 21 Oct 2026.
    "hl_earn_usdc": "6cd85774-b80b-5fd4-8194-7b4126b24634",
    # The HLP vault. Same start date; this is the API's APR field saved daily.
    "hl_hlp_usdc": "c676790b-ba37-5aa8-9ccf-d9a533daafdc",
    # External benchmark with long history: Aave v3 USDC on Ethereum.
    "aave_v3_usdc_ethereum": "aa70268e-4b52-42bf-a116-608b370f9501",
}


def fetch_pool_history(pool_id, max_tries=5):
    """Return the daily history of one pool as a DataFrame."""
    url = CHART_URL.format(pool_id=pool_id)
    for attempt in range(max_tries):
        response = requests.get(url, timeout=30)
        if response.status_code == 429:
            time.sleep(2 ** attempt)
            continue
        response.raise_for_status()
        return pd.DataFrame(response.json()["data"])
    raise RuntimeError(f"Still rate limited: {url}")