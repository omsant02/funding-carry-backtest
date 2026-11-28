"""Small read-only client for the Hyperliquid info endpoint.

Docs: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint
(read 28 Nov 2026). No signing or API wallet is needed for info requests.
"""
import time

import requests

INFO_URL = "https://api.hyperliquid.xyz/info"

# Protocol vault HLP, address from the official vaultDetails example.
HLP_VAULT = "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303"


def post_info(body, max_tries=5):
    """POST one info request and return the parsed JSON. Waits and retries on 429."""
    for attempt in range(max_tries):
        response = requests.post(INFO_URL, json=body, timeout=30)
        if response.status_code == 429:
            time.sleep(2 ** attempt)
            continue
        response.raise_for_status()
        return response.json()
    raise RuntimeError(f"Still rate limited after {max_tries} tries: {body}")


def spot_meta():
    return post_info({"type": "spotMeta"})


def vault_details(vault_address=HLP_VAULT):
    return post_info({"type": "vaultDetails", "vaultAddress": vault_address})


def all_borrow_lend_reserve_states():
    return post_info({"type": "allBorrowLendReserveStates"})