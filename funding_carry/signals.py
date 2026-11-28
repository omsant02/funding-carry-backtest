"""Signal checks for step 08a. Every function takes the table of one coin from signal_dev."""

HOURS_PER_YEAR = 24 * 365
TOLERANCE = 1e-12  # so that an average equal to the threshold is not lost to float noise


def yearly_pct(hourly_rate):
    """An hourly rate (fraction of notional) as % of notional a year."""
    return hourly_rate * HOURS_PER_YEAR * 100


def is_on(df, window, threshold):
    """True where the average of the past `window` hours is at or above the threshold."""
    return df[f"past_{window}h"] >= threshold - TOLERANCE


def correlation(df, window):
    """Correlation between the past average and the next-24-hour average."""
    return df[f"past_{window}h"].corr(df["next_24h"])


def summarize(df, window, threshold):
    """Two rows (ON and OFF): how the next 24 hours looked after each signal."""
    on = is_on(df, window, threshold)
    rows = []
    for group, mask in (("ON", on), ("OFF", ~on)):
        part = df[mask]
        rows.append({
            "group": group,
            "hours": len(part),
            "share_pct": round(len(part) / len(df) * 100, 1),
            "next24_yearly_pct": round(yearly_pct(part["next_24h"].mean()), 2),
            "next24_negative_pct": round((part["next_24h"] < 0).mean() * 100, 1),
        })
    return rows


def switches(df, window, threshold):
    """How many times the signal flips between ON and OFF."""
    on = is_on(df, window, threshold).astype(int)
    return int(on.diff().abs().sum())