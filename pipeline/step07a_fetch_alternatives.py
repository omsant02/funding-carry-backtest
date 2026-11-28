"""Step 07a: download raw HLP vault history and current lending rates.

Saves the raw JSON untouched in data/raw/, then prints what is inside,
so we look at the real shape before building anything on it.
"""
import json
from pathlib import Path

import pandas as pd

from funding_carry import hl_info

RAW_DIR = Path("data/raw")


def save(name, payload):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DIR / name
    path.write_text(json.dumps(payload))
    print(f"saved {path}")


def ms_to_text(ms):
    return pd.to_datetime(ms, unit="ms", utc=True).strftime("%Y-%m-%d %H:%M")


def show_vault(vault):
    print("\n--- HLP vault: what came back ---")  # basic facts
    print("name:", vault.get("name"))
    print("apr (field from the API):", vault.get("apr"))
    print("followers:", len(vault.get("followers", [])))

    print("\n--- HLP portfolio: one row per interval ---")  # series sizes
    rows = []
    for label, block in vault["portfolio"]:
        value = block["accountValueHistory"]
        pnl = block["pnlHistory"]
        rows.append({
            "interval": label,
            "points": len(value),
            "first": ms_to_text(value[0][0]) if value else None,
            "last": ms_to_text(value[-1][0]) if value else None,
            "first_value": value[0][1] if value else None,
            "last_value": value[-1][1] if value else None,
            "last_pnl": pnl[-1][1] if pnl else None,
        })
    print(pd.DataFrame(rows).to_string(index=False))


def show_lending(states, usdc_index, token_names):
    print("\n--- Lending reserves right now (one row per token) ---")
    rows = []
    for token_index, state in states:
        rows.append({
            "token": token_names.get(token_index, f"index {token_index}"),
            "index": token_index,
            "supply_rate": float(state["supplyYearlyRate"]),
            "borrow_rate": float(state["borrowYearlyRate"]),
            "utilization": float(state["utilization"]),
            "total_supplied": float(state["totalSupplied"]),
            "ltv": float(state["ltv"]),
        })
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))

    usdc = table[table["index"] == usdc_index]
    print(f"\nUSDC supply rate now: {usdc['supply_rate'].iloc[0] * 100:.2f}% a year")


def main():
    meta = hl_info.spot_meta()
    save("hl_spot_meta.json", meta)
    token_names = {t["index"]: t["name"] for t in meta["tokens"]}
    usdc_index = next(t["index"] for t in meta["tokens"] if t["name"] == "USDC")
    print(f"USDC token index: {usdc_index}")

    vault = hl_info.vault_details()
    save("hl_hlp_vault_details.json", vault)
    show_vault(vault)

    states = hl_info.all_borrow_lend_reserve_states()
    save("hl_borrow_lend_reserves.json", states)
    show_lending(states, usdc_index, token_names)


if __name__ == "__main__":
    main()