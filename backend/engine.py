"""Market data provenance, scoring, portfolio construction and historical simulation."""
from __future__ import annotations

from datetime import date, timedelta
from hashlib import sha256
from json import loads
from math import isfinite, sqrt
from pathlib import Path

import numpy as np

UNIVERSE = {item["ticker"]: item for item in loads(
    (Path(__file__).resolve().parents[1] / "public/universe.json").read_text()
)}
BENCHMARKS = {"S&P 500": "SPY", "Nasdaq": "ONEQ", "Dow Jones": "DIA"}
SECTOR_FACTORS = {"profitMargins", "fcfYield", "returnOnEquity", "debtToEquity", "trailingPE",
                  "priceToSalesTrailing12Months", "enterpriseToEbitda"}
POSITIVE_RATIOS = {"trailingPE", "priceToSalesTrailing12Months", "enterpriseToEbitda"}
FACTOR_LABELS = {
    "revenueGrowth": "Revenue growth", "earningsGrowth": "Earnings growth",
    "profitMargins": "Profit margin", "fcfYield": "Free cash flow yield",
    "returnOnEquity": "Return on equity", "debtToEquity": "Debt to equity",
    "trailingPE": "P/E", "priceToSalesTrailing12Months": "P/S",
    "enterpriseToEbitda": "EV/EBITDA", "momentum": "Six-month momentum",
    "recommendationMean": "Analyst ratings", "technical": "20-day price trend",
    "volatility": "Low volatility", "sharpe": "Risk-adjusted returns",
}
DEFENSIVE_SECTORS = {"Consumer Staples", "Health Care", "Utilities"}
GROWTH_SECTORS = {"Information Technology", "Communication Services", "Consumer Discretionary"}
WEIGHTS = {
    "revenueGrowth": (9, 1), "earningsGrowth": (9, 1), "profitMargins": (7, 1),
    "fcfYield": (8, 1), "returnOnEquity": (7, 1), "debtToEquity": (7, -1),
    "trailingPE": (5, -1), "priceToSalesTrailing12Months": (4, -1),
    "enterpriseToEbitda": (4, -1), "momentum": (9, 1), "recommendationMean": (8, -1),
    "technical": (7, 1), "volatility": (7, -1), "sharpe": (9, 1),
}
PROFILES = {
    "Conservative": {"count": 14, "penalty": 4.4, "return": .048, "vol": .14, "sector_cap": .30},
    "Moderate": {"count": 12, "penalty": .9, "return": .068, "vol": .20, "sector_cap": .36},
    "Aggressive": {"count": 10, "penalty": .42, "return": .092, "vol": .28, "sector_cap": .42},
}
PRESETS = {
    "Conservative": {"PG": .18, "JNJ": .17, "KO": .14, "PEP": .11, "DUK": .10,
                     "WMT": .10, "COST": .10, "SO": .10},
    "Moderate": {"MSFT": .16, "AAPL": .14, "JPM": .13, "UNH": .12, "COST": .12,
                 "XOM": .11, "JNJ": .11, "WMT": .11},
    "Aggressive": {"NVDA": .20, "MSFT": .16, "AMZN": .15, "GOOGL": .13, "AMD": .12,
                   "AAPL": .10, "ORCL": .08, "NFLX": .06},
}
SAMPLE_FEATURED = [
    (142.87, 2.34, 3480, 98), (428.76, 1.12, 3190, 96), (238.41, -.38, 3590, 94),
    (196.32, 1.86, 914, 93), (583.17, .94, 1470, 92), (212.54, 1.43, 2210, 91),
    (178.49, -.26, 2190, 90), (824.81, .62, 784, 89), (312.51, .83, 628, 88),
    (908.12, .64, 402, 88), (247.73, .54, 700, 87), (99.72, 1.42, 420, 86),
]

def rating(score):
    return "Buy" if score >= 80 else "Hold" if score >= 55 else "Sell"

def preset_weights(profile):
    """Fixed illustrative allocation. No current scores enter historical simulations."""
    return PRESETS[profile].copy()

def sample_stocks():
    result = []
    for i, item in enumerate(UNIVERSE.values()):
        price, change, cap, score = SAMPLE_FEATURED[i] if i < len(SAMPLE_FEATURED) else (
            round(34 + i * 71.314 % 638, 2), round(i * .723 % 6 - 3, 2),
            round(12 + i * 15.487 % 260, 1), max(28, 85 - (i - 12) // 5)
        )
        result.append(dict(item, price=price, change=change, cap=cap,
                           score=score, rank=i + 1, rating=rating(score), source="Sample"))
    return result

def business_days(start, end):
    return [day for i in range((end - start).days + 1)
            if (day := start + timedelta(days=i)).weekday() < 5]

def sample_history(ticker, start, end, reference=100):
    """Deterministic, calendar-anchored synthetic series with a common market factor."""
    epoch = date(2000, 1, 1)
    last = max(end, date(2025, 12, 31))
    days = business_days(epoch, last)
    seed = int.from_bytes(sha256(ticker.encode()).digest()[:4], "big")
    rng = np.random.default_rng(seed)
    market = np.random.default_rng(87).normal(.00025, .009, len(days))
    noise = rng.normal(.00005 + seed % 8 * .000025, .006 + seed % 7 * .001, len(days))
    values = np.exp(np.cumsum(market * (.65 + seed % 6 * .12) + noise))
    anchor = min(len(days)-1, int(np.searchsorted(days, date(2025, 12, 31))))
    values *= reference / values[anchor]
    return {day.isoformat(): float(value) for day, value in zip(days, values) if start <= day <= end}

def close_metrics(history, rf=.02):
    ordered = sorted(history)
    prices = np.asarray([history[day] for day in ordered], dtype=float)
    if not np.all(np.isfinite(prices) & (prices > 0)):
        raise ValueError("Price observations must be finite and positive.")
    daily = prices[1:] / prices[:-1] - 1
    vol, sharpe = risk_metrics(daily, rf) if len(daily) >= 20 else (None, None)
    out = {"volatility": vol, "sharpe": sharpe}
    if len(prices) >= 20:
        out["technical"] = float(prices[-1] / prices[-20:].mean() - 1)
    if len(prices) >= 127:
        out["momentum"] = float(prices[-1] / prices[-127] - 1)
    return out

def risk_metrics(daily, risk_free):
    vol = float(daily.std(ddof=1) * sqrt(252))
    daily_rf = (1 + risk_free) ** (1 / 252) - 1
    return vol, (float(daily.mean()) - daily_rf) * 252 / vol if vol > 1e-12 else None

def factor_value(metrics, key):
    value = metrics.get(key)
    if value is None or not isfinite(value):
        return None
    # Negative leverage from a negative equity denominator does not indicate low debt.
    if (key in POSITIVE_RATIOS and value <= 0) or (key == "debtToEquity" and value < 0):
        return None
    if key == "recommendationMean" and not 1 <= value <= 5:
        return None
    return value

def score_stocks(records):
    total = sum(weight for weight, _ in WEIGHTS.values())
    for row in records:
        row.update(score=0, estimated=[], factors={}, factorEstimates={}, factorPeerGroup={})
    for key, (weight, direction) in WEIGHTS.items():
        values = [factor_value(row["metrics"], key) for row in records]
        market = sorted(value * direction for value in values if value is not None)
        sector_peers = {}
        if key in SECTOR_FACTORS:
            for row, value in zip(records, values):
                if value is not None:
                    sector_peers.setdefault(row["sector"], []).append(value * direction)
            for group in sector_peers.values():
                group.sort()
        for row, value in zip(records, values):
            sector = sector_peers.get(row["sector"], [])
            peers = sector if len(sector) >= 5 else market
            row["factorPeerGroup"][key] = row["sector"] if peers is sector else "Universe"
            if value is None:
                row["estimated"].append(key)
                row["factorEstimates"][key] = float(np.median(peers) * direction) if peers else None
                score = .5
            else:
                left = np.searchsorted(peers, value * direction)
                right = np.searchsorted(peers, value * direction, side="right")
                score = float((left + right) / (2 * len(peers)))
            row["factors"][key] = round(score * 100)
            row["score"] += score * weight
    for row in records:
        row["score"] = round(row["score"] * 100 / total)
        missing_weight = sum(WEIGHTS[key][0] for key in row["estimated"])
        row["coverage"] = round(100 * (1 - missing_weight / total))
        row["ratingProvisional"] = row["coverage"] < 60
        row["rating"] = ("Hold" if row["ratingProvisional"] else
                         "Buy" if row["score"] >= 65 else
                         "Sell" if row["score"] <= 35 else "Hold")
        known = sorted((score, key) for key, score in row["factors"].items() if key not in row["estimated"])
        row["strengths"] = [FACTOR_LABELS[key] for score, key in reversed(known) if score >= 65][:3]
        row["weaknesses"] = [FACTOR_LABELS[key] for score, key in known if score <= 35][:3]
        growth = [row["factors"][key] for key in ("revenueGrowth", "earningsGrowth") if key not in row["estimated"]]
        outlook = float(np.mean(growth)) if growth else None
        row["growthOutlook"] = ("Insufficient data" if outlook is None else
                                "Above peers" if outlook >= 65 else
                                "Below peers" if outlook <= 35 else "In line with peers")
    return sorted(records, key=lambda row: (-row["score"], -row["coverage"], row["ticker"]))

def capped_simplex(values, lower, upper):
    """Euclidean projection onto fully invested, bounded long-only weights."""
    low = np.min(values - upper)
    high = np.max(values - lower)
    for _ in range(50):
        mid = (low + high) / 2
        if np.clip(values - mid, lower, upper).sum() > 1:
            low = mid
        else:
            high = mid
    return np.clip(values - (low + high) / 2, lower, upper)

def model_portfolio(profile, stocks, now):
    settings = PROFILES[profile]
    live = [s for s in stocks if s["source"] != "Sample" and s.get("metrics", {}).get("volatility")]
    count = settings["count"]
    per_sector = 3
    min_weight = .015
    max_weight = settings["sector_cap"] / per_sector

    def attributes(stock):
        sector = stock["sector"]
        metrics = stock.get("metrics", {})
        defensive = sector in DEFENSIVE_SECTORS
        growth = sector in GROWTH_SECTORS
        base_vol = metrics.get("volatility") or ((.135 if defensive else .25 if growth else .19) +
                                                  (stock["rank"] % 13) * .009)
        dividend = metrics.get("dividendYield")
        if dividend is None:
            dividend = (.027 if defensive else .006 if growth else .014) if stock["source"] == "Sample" else 0
        conviction = (stock["score"] - 50) * (stock.get("coverage", 100) / 100)
        expected = settings["return"] + conviction * .0007
        vol_excess = max(0, base_vol - settings["vol"])
        tilt = (.018 * defensive + dividend * .60 if profile == "Conservative" else
                .025 * growth if profile == "Aggressive" else .025 * growth + dividend * .24)
        utility = expected + tilt - settings["penalty"] * (base_vol ** 2 + .6 * vol_excess ** 2)
        return utility, base_vol, expected

    def select(pool):
        selected, sector_count = [], {}
        defensive_count = growth_count = 0
        for stock in sorted(pool, key=lambda s: (-attributes(s)[0], s["ticker"])):
            sector = stock["sector"]
            if sector_count.get(sector, 0) >= per_sector:
                continue
            defensive = sector in DEFENSIVE_SECTORS
            growth = sector in GROWTH_SECTORS
            if profile == "Moderate" and ((defensive and defensive_count >= 5) or (growth and growth_count >= 5)):
                continue
            selected.append(stock)
            defensive_count += defensive
            growth_count += growth
            sector_count[sector] = sector_count.get(sector, 0) + 1
            if len(selected) == count:
                break
        return selected, sector_count

    selected, sector_count = select(live)
    use_live = len(selected) == count
    if not use_live:
        selected, sector_count = select(sample_stocks())
    vols = np.array([attributes(s)[1] for s in selected])
    correlation = np.full((len(selected), len(selected)), .30)
    for i, a in enumerate(selected):
        for j, b in enumerate(selected):
            correlation[i, j] = 1 if i == j else .55 if a["sector"] == b["sector"] else .30
    cov = np.outer(vols, vols) * correlation
    returns = np.array([attributes(s)[2] for s in selected])
    weights = np.full(len(selected), 1/len(selected))
    tilt_returns = np.array([attributes(s)[0] + settings["penalty"] * attributes(s)[1] ** 2 for s in selected])
    gradient_step = min(1., 1 / (2 * settings["penalty"] * np.linalg.norm(cov, ord=2)))
    for _ in range(300):
        next_weights = capped_simplex(weights + gradient_step * (tilt_returns - 2 * settings["penalty"] * (cov @ weights)),
                                      min_weight, max_weight)
        if np.max(np.abs(next_weights - weights)) < 1e-9:
            weights = next_weights
            break
        weights = next_weights
    allocation = [dict(ticker=s["ticker"], sector=s["sector"], weight=round(float(w)*100, 4),
                       expected=round(float(r)*100, 2), volatility=round(float(v)*100, 2))
                  for s,w,r,v in zip(selected, weights, returns, vols)]
    sectors = {sector: round(sum(a["weight"] for a in allocation if a["sector"] == sector), 2) for sector in sector_count}
    vol = float(sqrt(weights @ cov @ weights))
    expected = float(weights @ returns)
    return dict(profile=profile, allocation=allocation, sectors=sectors, expected=round(100*expected,2),
                risk=min(100,round(vol*320)), volatility=round(100*vol,2), source="Estimated" if use_live else "Sample · Estimated",
                growth=[dict(date=str(now.year+i),Portfolio=round(10000*(1+expected)**i,2)) for i in range(6)],
                correlation=correlation.round(2).tolist(),
                assumptions={
                    "expectedReturn": "Annual total-return scenario based on profile and score coverage",
                    "covariance": "Estimated by stock volatility and fixed within-sector and cross-sector correlations",
                    "volatilityPreference": round(settings["vol"] * 100),
                    "maxSectorWeight": round(settings["sector_cap"] * 100),
                    "maxPositionWeight": round(max_weight * 100),
                    "minimumWeight": round(min_weight * 100, 2),
                    "riskScore": "Annualized volatility mapped to a scale of 0 to 100",
                    "initialCapital": 10000,
                    "horizonYears": 5,
                })

def rebalance_at_close(holdings, target, fee_rate):
    marked_value = float(holdings.sum())
    if fee_rate == 0 or np.max(np.abs(marked_value * target - holdings)) <= 1e-12 * marked_value:
        return marked_value
    # Find the post-fee capital whose target holdings pay exactly their own traded notional.
    low, high = 0., marked_value
    for _ in range(48):
        remaining = (low + high) / 2
        fee = fee_rate * float(np.abs(remaining * target - holdings).sum())
        if remaining + fee > marked_value:
            high = remaining
        else:
            low = remaining
    return (low + high) / 2

def backtest(histories, weights, benchmarks, initial, frequency, fee_bps, risk_free):
    if not weights or any(not isfinite(w) or w < 0 for w in weights.values()) or not any(weights.values()):
        raise ValueError("Supply at least one positive, finite, long-only weight.")
    if not isfinite(initial) or initial <= 0:
        raise ValueError("Initial capital must be positive and finite.")
    if frequency not in ("none", "monthly", "quarterly"):
        raise ValueError("Rebalance frequency must be none, monthly, or quarterly.")
    if not isfinite(fee_bps) or not 0 <= fee_bps <= 1000:
        raise ValueError("Rebalance fees must be between 0 and 1000 basis points.")
    if not isfinite(risk_free) or risk_free <= -1:
        raise ValueError("Annual risk-free rate must be greater than -100%.")
    if "Portfolio" in benchmarks:
        raise ValueError("Portfolio is reserved as the strategy series name.")
    positions = {symbol: weight for symbol, weight in weights.items() if weight > 0}
    symbols = list(positions)
    required = set(symbols) | set(benchmarks.values())
    if missing := required - histories.keys():
        raise ValueError(f"Missing price history for {', '.join(sorted(missing))}.")
    dates = sorted(set.intersection(*(set(histories[s]) for s in required)))
    if len(dates) < 30:
        raise ValueError("At least 30 common trading observations are required.")
    by_symbol = {symbol: np.array([histories[symbol][day] for day in dates], dtype=float)
                 for symbol in required}
    if any(not np.all(np.isfinite(values) & (values > 0)) for values in by_symbol.values()):
        raise ValueError("Price observations must be finite and positive.")
    prices = np.column_stack([by_symbol[symbol] for symbol in symbols])
    target = np.array(list(positions.values()), dtype=float)
    target /= target.max()
    target /= target.sum()
    shares = initial * target / prices[0]
    values = [initial]
    fees_paid = 0.
    rebalances = 0
    for i, (day, price) in enumerate(zip(dates[1:], prices[1:]), 1):
        holdings = shares * price
        balance = float(holdings.sum())
        previous = dates[i-1]
        month_changed = day[:7] != previous[:7]
        quarter_changed = (day[:4], (int(day[5:7])-1)//3) != (previous[:4], (int(previous[5:7])-1)//3)
        rebalance = (frequency == "monthly" and month_changed) or (frequency == "quarterly" and quarter_changed)
        if rebalance:
            remaining = rebalance_at_close(holdings, target, fee_bps / 10000)
            fees_paid += balance - remaining
            balance = remaining
            rebalances += 1
            shares = balance * target / price
        values.append(balance)
    series = {"Portfolio": np.array(values)}
    for name, symbol in benchmarks.items():
        close = by_symbol[symbol]
        series[name] = initial * close / close[0]
    elapsed = (date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days / 365.2425
    years = [(day[:4], i) for i, day in enumerate(dates) if i == len(dates)-1 or dates[i+1][:4] != day[:4]]
    stats, annual = {}, {}
    for name, values in series.items():
        daily = values[1:] / values[:-1] - 1
        vol, sharpe = risk_metrics(daily, risk_free)
        ratio = float(values[-1]/values[0])
        stats[name] = dict(cagr=100*(ratio**(1/elapsed)-1), total=100*(ratio-1),
                           drawdown=100*float((values/np.maximum.accumulate(values)-1).min()),
                           sharpe=sharpe, volatility=100*vol)
        prior = 0
        for year, i in years:
            annual.setdefault(year, {})[name] = round(100*(values[i]/values[prior]-1), 2)
            prior = i
    indices = np.linspace(0, len(dates)-1, min(450, len(dates)), dtype=int)
    curve = [dict(date=dates[i], **{name:round(float(values[i]),2) for name,values in series.items()})
             for i in indices]
    return dict(stats=stats, annual=annual, curve=curve, observations=len(dates), start=dates[0], end=dates[-1],
                assumptions={
                    "weights": {symbol: float(weight) for symbol, weight in zip(symbols, target)},
                    "benchmarkProxies": benchmarks,
                    "investedAt": "First shared closing observation",
                    "priceModel": "Total return using adjusted closes when available",
                    "calendar": "Intersection of available trading observations across all holdings and benchmarks",
                    "rebalanceFrequency": frequency,
                    "annualRiskFreeRate": risk_free,
                    "feeBps": fee_bps,
                    "feeBase": "Gross dollars bought and sold at each rebalance. Entry and benchmark fees excluded.",
                    "feesPaid": round(fees_paid, 2),
                    "rebalances": rebalances,
                    "selection": "Fixed holdings selected outside the simulation. Point-in-time membership and rankings are unavailable.",
                })
