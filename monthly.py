"""One stock a month: the strongest calm riser among fast growers that you can afford and don't already own, with an index fund beside it.

The rule is the board's own (rising.classify, ordered by rising.strong), so nothing here is a second opinion. Each month's
pick is written down once, on the first scan of the month, and never changed: the "how it's doing" table is a real
record against the Nifty 500, not a backtest.

    python monthly.py        # this month's pick, as the screen shows it
"""
import io

import pandas as pd

import rising
from config import DATA, nse_session
from safeio import read_json, save_csv, save_json

PLAN, PICKS, INDEX = DATA / "plan.json", DATA / "monthly_picks.csv", DATA / "nifty500.json"
PROOF = ("return a year if you had put in ₹500 a month from January 2024 to December 2026, using only what was public each day. "
         "costs are included, tax is not. exits follow the app's own rule.")
PROOF_BARS = [("one of its top 5 each month: the middle investor", 38, "about 38%", "best"), ("always its first pick", 35, "35%", ""),
              ("the steadiest stock (the app's rule before)", 26, "26%", ""), ("one of its top 5: the unlucky 1 in 10", 19, "under 19%", ""),
              ("Nifty 500", 4, "4%", "index"), ("random stocks", -10, "about −10%", "index")]
COLS = ["month", "date", "symbol", "price", "status", "score", "budget", "skipped"]


def plan():
    return {"amount": 1000, "stock_share": 50, "exclude": [], **read_json(PLAN, {})}


def save_plan(amount, stock_share, exclude):
    save_json(PLAN, dict(amount=int(amount), stock_share=int(stock_share), exclude=list(exclude)))


def budget(p):
    return p["amount"] * p["stock_share"] / 100


def choose(board, max_price, held=(), vetoes=None, exclude=()):
    """-> (row or None, [(symbol, why it was passed over)]). The first of rising.strong that passes. vetoes: {symbol: reason} for live red flags (NSE watch list, serious filings), which have no history to test."""
    vetoes, passed = vetoes or {}, []
    for r in rising.strong(board).itertuples():
        why = ("you already own it" if r.symbol in held else
               vetoes.get(r.symbol) or
               ("a sector you left out" if getattr(r, "industry", None) in exclude else
                f"one share costs ₹{r.close:,.0f}" if r.close > max_price else None))
        if why is None:
            return r, passed
        passed.append((r.symbol, why))
    return None, passed


def restricted(stage):
    """NSE puts stocks on its watch list just for rising a lot. Stage I only asks for full payment, which a delivery buyer
    makes anyway, and the test had such stocks in it. Later stages limit the daily move and the trading itself."""
    return not str(stage).endswith("TASM) - Stage I")


def vetoes():
    import longterm
    try:
        import insights
        watch = insights.surveillance()
    except Exception:  # NSE not answering must not stop the pick
        watch = {}
    return {**{s: "NSE limits trading in it" for s, stage in watch.items() if restricted(stage)},
            **{s: f"serious filing: {w}" for s, w in longterm._filing_flags().items()}}


def picks():
    return pd.read_csv(PICKS, dtype={"skipped": str}) if PICKS.exists() else pd.DataFrame(columns=COLS)


def lock(board, held=()):
    """This month's pick: the saved one, or choose and save it now. A month with no pick is saved too (symbol empty)."""
    day = pd.Timestamp(board["asof"].dropna().max())
    month, old = f"{day:%Y-%m}", picks()
    if month not in set(old.month):
        p = plan()
        r, passed = choose(board, budget(p), held, vetoes(), p["exclude"])
        new = dict(month=month, date=str(day.date()), symbol=r.symbol if r else None, price=r.close if r else None,
                   status=r.status if r else None, score=r.score if r else None, budget=budget(p),
                   skipped="; ".join(f"{s}: {w}" for s, w in passed[:8]))
        old = pd.DataFrame([*old.to_dict("records"), new], columns=COLS)
        save_csv(old, PICKS, index=False)
    return old[old.month == month].iloc[0]


def unlock(month):
    """Choose again after the plan changes (only the current month; past months are the record)."""
    p = picks()
    save_csv(p[p.month != month], PICKS, index=False)


def nifty500(days):
    """{date: Nifty 500 close} from NSE's daily index file, cached for good. A day NSE has no file for is left out."""
    have = read_json(INDEX, {})
    todo = [d for d in dict.fromkeys(map(str, days)) if d not in have]
    if todo:
        s = nse_session()
        for d in todo:
            r = s.get(f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{pd.Timestamp(d):%d%m%Y}.csv", timeout=20)
            if r.ok and "Index Name" in r.text[:200]:
                x = pd.read_csv(io.StringIO(r.text)).set_index("Index Name")["Closing Index Value"]
                have[d] = float(x["Nifty 500"])
        save_json(INDEX, have)
    return have


def record(d, asof, index):
    """Past picks (with today's price in `now`) against the Nifty 500 over the same days."""
    nifty = [index[asof] / index[x] - 1 if x in index and asof in index else float("nan") for x in d.date]
    return d.assign(ret=d.now / d.price - 1, nifty=nifty)


if __name__ == "__main__":
    import portfolio
    b = pd.read_csv(DATA / "rising_latest.csv")
    r, passed = choose(b, budget(plan()), set(portfolio.open_positions().symbol), vetoes(), plan()["exclude"])
    print(f"{r.symbol} ₹{r.close:,.2f} · {r.status} · calm strength {r.strength:.0f}" if r else "no stock passes: index fund only")
    print("passed over:", "; ".join(f"{s} ({w})" for s, w in passed) or "none")
