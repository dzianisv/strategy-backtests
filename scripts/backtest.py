#!/usr/bin/env python3
"""Backtest 4 manager strategies as far as public data allows.

Impulse: rule replica on current S&P 500 constituents (survivorship bias).
Others: static allocation proxies with ETFs (not the managers).
Data: Yahoo Finance daily adjusted close, keyless, cached in ../data/.
"""
import concurrent.futures as cf
import json
import os
import re
import time
import urllib.parse
import urllib.request

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 strategy-backtest/1.0"}
START_TS = 946684800  # 2000-01-01
END_TS = int(time.time()) + 86400


def fetch_yahoo(sym):
    cache = os.path.join(DATA, sym.replace("/", "_") + ".csv")
    if os.path.exists(cache):
        s = pd.read_csv(cache, index_col=0, parse_dates=True)["adjclose"]
        return sym, s
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(sym)}?period1={START_TS}&period2={END_TS}"
           f"&interval=1d&events=div,splits")
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            res = d["chart"]["result"][0]
            ts = res.get("timestamp", [])
            adj = res["indicators"]["adjclose"][0]["adjclose"]
            idx = pd.to_datetime(ts, unit="s", utc=True).tz_convert(None).normalize()
            s = pd.Series(adj, index=idx, name="adjclose").dropna()
            s = s[~s.index.duplicated(keep="last")].sort_index()
            s.to_csv(cache)
            return sym, s
        except Exception as e:
            if attempt == 3:
                print(f"FAIL {sym}: {e}")
                return sym, None
            time.sleep(2 * (attempt + 1))


def fetch_many(symbols):
    out = {}
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for sym, s in ex.map(fetch_yahoo, symbols):
            if s is not None and len(s) > 100:
                out[sym] = s
    print(f"fetched {len(out)}/{len(symbols)} series")
    return out


def sp500_constituents():
    cache = os.path.join(DATA, "sp500_constituents.json")
    if os.path.exists(cache):
        return json.load(open(cache))
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    req = urllib.request.Request(url, headers=UA)
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    tbl = re.search(r'id="constituents".*?</table>', html, re.S).group(0)
    syms = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", tbl, re.S)[1:]:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if cells:
            syms.append(re.sub(r"<[^>]+>", "", cells[0]).strip())
    syms = [s.replace(".", "-") for s in syms]  # Yahoo format BRK-B
    json.dump(syms, open(cache, "w"))
    return syms


def metrics(ret):
    ret = ret.dropna()
    if len(ret) < 252:
        return None
    eq = (1 + ret).cumprod()
    years = len(ret) / 252
    cagr = eq.iloc[-1] ** (1 / years) - 1
    vol = ret.std() * np.sqrt(252)
    sharpe = ret.mean() / ret.std() * np.sqrt(252) if ret.std() > 0 else np.nan
    dd = eq / eq.cummax() - 1
    yearly = (1 + ret).groupby(ret.index.year).prod() - 1
    full_years = yearly.iloc[:-1] if ret.index[-1].month < 12 else yearly
    return {
        "start": ret.index[0].date().isoformat(),
        "end": ret.index[-1].date().isoformat(),
        "cagr": cagr, "vol": vol, "sharpe": sharpe,
        "maxdd": dd.min(),
        "worst_year": full_years.min(),
        "worst_year_label": int(full_years.idxmin()),
        "ret_2022": yearly.get(2022, np.nan),
        "total": eq.iloc[-1] - 1,
    }


def apply_fee(ret, fee):
    return (1 + ret) * (1 - fee) ** (1 / 252) - 1


def alpha_beta(ret, bench, rf):
    """OLS on daily excess returns vs SPY; rf = BIL daily return.

    alpha_ann is arithmetic: daily intercept x 252.
    """
    df = pd.concat([ret.rename("y"), bench.rename("x"), rf.rename("rf")],
                   axis=1).dropna()
    if len(df) < 252:
        return {"beta_spy": np.nan, "alpha_ann_spy": np.nan, "r2_spy": np.nan}
    y = df["y"] - df["rf"]
    x = df["x"] - df["rf"]
    beta = y.cov(x) / x.var()
    alpha_daily = y.mean() - beta * x.mean()
    return {"beta_spy": beta, "alpha_ann_spy": alpha_daily * 252,
            "r2_spy": y.corr(x) ** 2}


def portfolio_returns(prices, weights, freq="ME"):
    """Monthly rebalance to weights, drift intra-period. prices: DataFrame."""
    px = prices.dropna()
    rets = px.pct_change().dropna()
    w = pd.Series(weights, dtype=float)
    w = w / w.sum()
    # rebalance dates: last trading day of each month
    rebal = set(rets.groupby([rets.index.year, rets.index.month]).tail(1).index)
    cur = w.copy()
    out = []
    for date, row in rets.iterrows():
        r = float((cur * row).sum())
        out.append((date, r))
        cur = cur * (1 + row)
        cur = cur / cur.sum()
        if date in rebal:
            cur = w.copy()
    return pd.Series(dict(out))


def impulse_backtest(prices, weighting="return", cost_bp=10, top_n=25, lookback=30):
    """Weekly: top_n by prior lookback-day return at week-end close."""
    rets = prices.pct_change()
    # week-end trading days
    wk = prices.groupby([prices.index.year, prices.index.isocalendar().week.values]).tail(1).index
    wk = [d for d in wk if prices.index.get_loc(d) >= lookback]
    daily = pd.Series(0.0, index=prices.index)
    turnovers = []
    prev_w = pd.Series(dtype=float)
    for i, d in enumerate(wk[:-1]):
        loc = prices.index.get_loc(d)
        past = prices.iloc[loc] / prices.iloc[loc - lookback] - 1
        past = past.dropna()
        if len(past) < 100:
            continue
        top = past.nlargest(top_n)
        if weighting == "equal":
            w = pd.Series(1 / top_n, index=top.index)
        else:
            pos = top.clip(lower=0)
            w = pos / pos.sum() if pos.sum() > 0 else pd.Series(1 / top_n, index=top.index)
        # turnover vs drifted previous weights (approx: prev target)
        allidx = w.index.union(prev_w.index)
        delta = (w.reindex(allidx, fill_value=0) - prev_w.reindex(allidx, fill_value=0)).abs().sum()
        turnovers.append(delta / 2)
        cost = delta * cost_bp / 10000
        nxt = wk[i + 1]
        seg = rets.loc[(rets.index > d) & (rets.index <= nxt), w.index]
        if seg.empty:
            continue
        # drift weights through the week
        cur = w.copy()
        first = True
        for date, row in seg.iterrows():
            row = row.fillna(0)
            r = float((cur * row).sum())
            if first:
                r = (1 + r) * (1 - cost) - 1
                first = False
            daily.loc[date] = r
            cur = cur * (1 + row)
            if cur.sum() > 0:
                cur = cur / cur.sum()
        prev_w = w
    daily = daily[daily.index >= wk[0]]
    # trim leading zeros before first holding week
    nz = daily[daily != 0]
    if len(nz):
        daily = daily[daily.index >= nz.index[0]]
    ann_turn = float(np.mean(turnovers) * 52) if turnovers else np.nan
    return daily, ann_turn


PROXIES = {
    "Go Global proxy": {
        "SPY": 0.47 * 0.64, "MCHI": 0.47 * 0.17, "VGK": 0.47 * 0.15,
        "ILF": 0.47 * 0.04, "DBC": 0.11, "BTC-USD": 0.02,
        "BIL": 0.145, "IEF": 0.145, "TLT": 0.11,
    },
    "InterBalance proxy": {"ACWI": 0.37, "BND": 0.55, "GLD": 0.05, "BIL": 0.03},
    "Rational Diversification proxy": {
        # geography 42/14/14/5/5 normalized to 61% stocks
        "SPY": 0.61 * 42 / 80, "VGK": 0.61 * 14 / 80, "VWO": 0.61 * 14 / 80,
        "ILF": 0.61 * 5 / 80, "EFA": 0.61 * 5 / 80,
        "BIL": 0.32, "BND": 0.04, "DBC": 0.03,
    },
    "Benchmark SPY": {"SPY": 1.0},
    "Benchmark ACWI": {"ACWI": 1.0},
    "Benchmark 60/40": {"SPY": 0.6, "BND": 0.4},
}
ETF_SYMBOLS = sorted({s for w in PROXIES.values() for s in w})


def main():
    etfs = fetch_many(ETF_SYMBOLS)
    etf_px = pd.DataFrame(etfs).sort_index()
    # align to SPY trading calendar, forward-fill BTC weekends etc.
    cal = etf_px["SPY"].dropna().index
    etf_px = etf_px.reindex(cal).ffill()

    series = {}
    for name, w in PROXIES.items():
        series[name] = portfolio_returns(etf_px[list(w)], w)

    consts = sp500_constituents()
    print(f"constituents: {len(consts)}")
    stocks = fetch_many(consts)
    spx = pd.DataFrame(stocks).sort_index().reindex(cal).ffill(limit=5)
    print(f"stock panel: {spx.shape}, {spx.index[0].date()}..{spx.index[-1].date()}, "
          f"names with data at end: {spx.iloc[-1].notna().sum()}")

    turn = {}
    for weighting in ["equal", "return"]:
        for bp in [0, 10, 50]:
            r, t = impulse_backtest(spx, weighting, bp)
            series[f"Impulse {weighting}-w {bp}bp"] = r
            turn[f"Impulse {weighting}-w {bp}bp"] = t
            print(f"Impulse {weighting} {bp}bp: {r.index[0].date()}..{r.index[-1].date()} "
                  f"ann one-way turnover {t:.1f}x")

    # common period: all headline series available
    headline = ["Go Global proxy", "InterBalance proxy",
                "Rational Diversification proxy", "Impulse return-w 10bp",
                "Benchmark SPY", "Benchmark ACWI", "Benchmark 60/40"]
    common_start = max(series[h].index[0] for h in headline)
    common_end = min(series[h].index[-1] for h in headline)
    print(f"common period: {common_start.date()}..{common_end.date()}")

    # beta/alpha vs SPY, daily excess returns, risk-free = BIL
    rf = etf_px["BIL"].pct_change()
    bench = series["Benchmark SPY"]
    rows = []
    for name, r in series.items():
        for period, rr in [("common", r.loc[common_start:common_end]),
                           ("max", r)]:
            m = metrics(rr)
            if m:
                rows.append({"strategy": name, "period": period,
                             "turnover_ann": turn.get(name, np.nan), **m,
                             **alpha_beta(rr, bench, rf)})
            for fee in [0.005, 0.01, 0.02]:
                if period == "common" and name in headline:
                    fr = apply_fee(rr, fee)
                    m = metrics(fr)
                    rows.append({"strategy": f"{name} fee {fee:.1%}",
                                 "period": period,
                                 "turnover_ann": turn.get(name, np.nan), **m,
                                 **alpha_beta(fr, bench, rf)})
    df = pd.DataFrame(rows)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    df.to_csv(os.path.join(ROOT, "results", "metrics.csv"), index=False)

    # chart: growth of $1M, common period, 4 strategies + SPY, log scale
    chart_series = [
        ("Impulse return-w 10bp", "Impulse (10 б.п.)"),
        ("Go Global proxy", "Go Global (прокси)"),
        ("Rational Diversification proxy", "Rational (прокси)"),
        ("InterBalance proxy", "InterBalance (прокси)"),
        ("Benchmark SPY", "S&P 500 (SPY)"),
    ]
    plt.figure(figsize=(10, 5.6))
    for key, label in chart_series:
        r = series[key].loc[common_start:common_end]
        eq = (1 + r).cumprod() * 1_000_000
        # prepend the $1M starting point one day before first return
        start_point = pd.Series([1_000_000.0],
                                index=[eq.index[0] - pd.Timedelta(days=1)])
        eq = pd.concat([start_point, eq])
        plt.plot(eq.index, eq.values, label=label, lw=1.8)
        plt.annotate(f"${eq.iloc[-1] / 1e6:.2f}M",
                     (eq.index[-1], eq.iloc[-1]),
                     textcoords="offset points", xytext=(6, 0),
                     va="center", fontsize=10, fontweight="bold")
    plt.yscale("log")
    plt.ylabel("$ (лог. шкала)")
    plt.title(f"$1M с {common_start.date()} по {common_end.date()}")
    plt.legend(fontsize=9, loc="upper left")
    plt.grid(True, which="both", alpha=0.3)
    plt.tight_layout()
    chart = os.path.join(ROOT, "charts", "growth_1m.png")
    plt.savefig(chart, dpi=150, bbox_inches="tight")
    print("chart:", chart)

    pd.set_option("display.width", 250)
    show = df[df.period == "common"].copy()
    for c in ["cagr", "vol", "maxdd", "worst_year", "ret_2022", "total"]:
        show[c] = (show[c] * 100).round(1)
    show["sharpe"] = show["sharpe"].round(2)
    show["turnover_ann"] = show["turnover_ann"].round(1)
    show["alpha_ann_spy"] = (show["alpha_ann_spy"] * 100).round(1)
    show["beta_spy"] = show["beta_spy"].round(2)
    show["r2_spy"] = show["r2_spy"].round(2)
    print(show[["strategy", "start", "end", "cagr", "vol", "sharpe", "maxdd",
                "worst_year", "worst_year_label", "ret_2022", "turnover_ann",
                "beta_spy", "alpha_ann_spy", "r2_spy"]]
          .to_string(index=False))
    print("\nMAX PERIOD")
    show = df[df.period == "max"].copy()
    for c in ["cagr", "vol", "maxdd", "worst_year", "ret_2022", "total"]:
        show[c] = (show[c] * 100).round(1)
    show["sharpe"] = show["sharpe"].round(2)
    print(show[["strategy", "start", "end", "cagr", "vol", "sharpe", "maxdd",
                "worst_year", "ret_2022"]].to_string(index=False))


if __name__ == "__main__":
    main()
