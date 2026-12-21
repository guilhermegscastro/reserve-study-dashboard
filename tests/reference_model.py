"""Independent reference model, written separately from engine.py.

Plain Python loops, no NumPy and no A/B linear form. It finds the year 1
contribution by bisection on a forward simulation, so it shares no solving
logic with the engine. Used only to cross-check the engine in tests.
"""


def replaced(y, ul, yl):
    return y >= 1 and y >= yl and (y - yl) % ul == 0


def effective_age(y, ul, yl):
    if y < yl:
        return ul - (yl - y)
    return (y - yl) % ul


def simulate(components, start, inflation, interest, increase, years, c1):
    """Return lists (balance, ffb) for years 0..years."""
    balance = [start]
    ffb = []
    for y in range(years + 1):
        f = 0.0
        for c in components:
            f += c["cost_today"] * (1 + inflation) ** y * effective_age(y, c["useful_life"], c["years_left"]) / c["useful_life"]
        ffb.append(f)
        if y == 0:
            continue
        spend = sum(
            c["cost_today"] * (1 + inflation) ** y
            for c in components
            if replaced(y, c["useful_life"], c["years_left"])
        )
        prev = balance[-1]
        contrib = c1 * (1 + increase) ** (y - 1)
        balance.append(prev + contrib + prev * interest - spend)
    return balance, ffb


def meets(balance, ffb, kind, cushion=0.0, min_percent=0.0, full_year=None):
    for y in range(1, len(balance)):
        if kind == "baseline":
            need = 0.0
        elif kind == "cushion":
            need = cushion
        elif kind == "threshold":
            need = max(min_percent * ffb[y], 0.0)
        elif kind == "full":
            need = ffb[y] if y >= full_year else 0.0
        else:
            raise ValueError(kind)
        if balance[y] < need - 1e-6:
            return False
    return True


def bisect_contribution(components, start, inflation, interest, increase, years, kind, **target):
    lo, hi = 0.0, 1.0
    while not meets(*simulate(components, start, inflation, interest, increase, years, hi), kind, **target):
        hi *= 2
    if meets(*simulate(components, start, inflation, interest, increase, years, lo), kind, **target):
        return 0.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if meets(*simulate(components, start, inflation, interest, increase, years, mid), kind, **target):
            hi = mid
        else:
            lo = mid
        if hi - lo < 1e-4:
            break
    return hi
