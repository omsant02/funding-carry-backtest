"""Backtest of an ON/OFF rule on one coin's hourly table (step 08b)."""
from funding_carry import signals


def on_blocks(on):
    """Number of separate ON stretches. Each stretch costs one entry and one exit."""
    starts = int((on.astype(int).diff() == 1).sum())
    return starts + int(bool(on.iloc[0]))  # a stretch already running at the first hour


def run(d, on, round_trip_cost, name):
    """Income, cost and net result of one rule. `on` is True where we hold the carry."""
    years = len(d) / signals.HOURS_PER_YEAR
    income_on = d.loc[on, "income"].sum()    # funding earned while holding
    income_off = d.loc[~on, "income"].sum()  # funding we skipped while out
    blocks = on_blocks(on)
    cost = blocks * round_trip_cost
    return {
        "strategy": name,
        "on_pct": round(on.mean() * 100, 1),
        "blocks": blocks,
        "income_while_on": round(income_on / years * 100, 2),
        "skipped_while_off": round(income_off / years * 100, 2),
        "cost": round(cost / years * 100, 2),
        "net": round((income_on - cost) / years * 100, 2),
    }