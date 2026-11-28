"""Turn the raw alternative-yield downloads into numbers that can sit next to the carry.

All rates are in % a year. Inputs are the files saved by steps 07a and 07b in data/raw/.
"""
import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/raw")
CARRY_START = pd.Timestamp("2023-06-08")  # hourly funding period starts here (step 06)
MIN_TVL_USD = 1_000_000  # days or gaps where the pool/vault started smaller are dropped as noise


def load_defillama(name: str) -> pd.DataFrame:
    """Daily snapshots saved by step 07b, untouched. 'date' is the UTC day, cut from the text."""
    df = pd.read_csv(RAW_DIR / f"defillama_{name}.csv")
    df["date"] = pd.to_datetime(df["timestamp"].str[:10])
    return df[["date", "tvlUsd", "apy"]]


def clean_defillama(df: pd.DataFrame, name: str):
    """Apply the cleaning rules. Returns (clean table, one-row report of what changed)."""
    mean_raw = df["apy"].mean()
    df = df.sort_values("date")
    duplicates = int(df.duplicated("date", keep="last").sum())
    df = df.drop_duplicates("date", keep="last")

    all_days = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    missing_days = len(all_days) - len(df)

    small_pool = int((df["tvlUsd"] < MIN_TVL_USD).sum())
    df = df[df["tvlUsd"] >= MIN_TVL_USD]

    zero_rate = int((df["apy"] == 0).sum())
    clean = df[df["apy"] > 0].reset_index(drop=True)

    report = {
        "pool": name,
        "rows_raw": len(df) + small_pool + duplicates,
        "duplicate_days": duplicates,
        "missing_days": missing_days,
        "pool_under_1m": small_pool,
        "rate_exactly_0": zero_rate,
        "rows_clean": len(clean),
        "mean_raw": round(mean_raw, 2),
        "mean_clean": round(clean["apy"].mean(), 2),
        "median_clean": round(clean["apy"].median(), 2),
    }
    return clean, report


def yearly_average_rate(df: pd.DataFrame, start=CARRY_START) -> pd.DataFrame:
    """Average of the daily yearly-rates in each calendar year, from `start` on."""
    df = df[df["date"] >= start].copy()
    df["year"] = df["date"].dt.year
    out = df.groupby("year")["apy"].agg(days="count", mean_pct="mean", median_pct="median")
    return out.round(2).reset_index()


def window_average_rate(df: pd.DataFrame, start) -> float:
    """Average daily yearly-rate from `start` to the end of the data."""
    return round(df[df["date"] >= pd.Timestamp(start)]["apy"].mean(), 2)


def load_vault_series(interval: str = "allTime") -> pd.DataFrame:
    """HLP account value and cumulative profit for one interval of vaultDetails."""
    vault = json.loads((RAW_DIR / "hl_hlp_vault_details.json").read_text())
    block = dict(vault["portfolio"])[interval]
    value = pd.DataFrame(block["accountValueHistory"], columns=["ms", "value"])
    pnl = pd.DataFrame(block["pnlHistory"], columns=["ms", "pnl"])
    df = value.merge(pnl, on="ms")
    df["value"] = df["value"].astype(float)
    df["pnl"] = df["pnl"].astype(float)
    df["time"] = pd.to_datetime(df["ms"], unit="ms", utc=True).dt.tz_localize(None)
    return df.sort_values("time").reset_index(drop=True)


def interval_returns(series: pd.DataFrame, min_start_value: float = MIN_TVL_USD) -> pd.DataFrame:
    """Return per gap between two points = profit in the gap / value at its start.

    Using profit (not the change in value) keeps deposits and withdrawals out of it.
    Gaps where the vault started below `min_start_value` are skipped: a tiny vault
    turns a few lucky days into a huge percentage.
    """
    s = series.copy()
    s["days"] = s["time"].diff().dt.total_seconds() / 86400
    s["profit"] = s["pnl"].diff()
    s["start_value"] = s["value"].shift(1)
    s = s[s["start_value"] >= min_start_value].copy()
    s["r"] = s["profit"] / s["start_value"]
    s["year"] = s["time"].dt.year
    return s


def yearly_realized(returns: pd.DataFrame, start=CARRY_START) -> pd.DataFrame:
    """Realized yield per calendar year (simple, not compounded), from `start` on."""
    r = returns[returns["time"] >= start]
    g = r.groupby("year").agg(points=("r", "count"), days=("days", "sum"), r_sum=("r", "sum"))
    g["yield_pct"] = (g["r_sum"] / g["days"] * 365 * 100).round(2)
    g["days"] = g["days"].round(1)
    return g.reset_index()[["year", "points", "days", "yield_pct"]]


def window_realized(returns: pd.DataFrame, start=None) -> float:
    """Realized yield over a window (the whole series if start is None)."""
    r = returns if start is None else returns[returns["time"] >= pd.Timestamp(start)]
    return round(r["r"].sum() / r["days"].sum() * 365 * 100, 2)