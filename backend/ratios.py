"""Financial ratio values and like-for-like sector comparisons."""
from math import isfinite
from statistics import median

RATIOS = (
    ("trailingPE", "Trailing P/E", "Valuation", "multiple",
     "Price per dollar of trailing earnings. A premium can reflect stronger growth expectations."),
    ("priceToSalesTrailing12Months", "Price-to-sales", "Valuation", "multiple",
     "Market value per dollar of trailing revenue. Compare alongside profit margins."),
    ("enterpriseToEbitda", "EV/EBITDA", "Valuation", "multiple",
     "Enterprise value per dollar of EBITDA. Capital spending and debt can still differ."),
    ("profitMargins", "Net profit margin", "Profitability", "percent",
     "Share of revenue kept as net profit. A higher margin indicates more profit per dollar of sales."),
    ("returnOnEquity", "Return on equity", "Profitability", "percent",
     "Net profit relative to shareholder equity. Greater leverage can raise this ratio."),
    ("fcfYield", "Free cash flow yield", "Cash flow and income", "percent",
     "Free cash flow relative to market value. A negative yield means the business used cash after capital spending."),
    ("dividendYield", "Dividend yield", "Cash flow and income", "percent",
     "Annual dividends relative to share price. Check payout sustainability when yield is high."),
    ("debtToEquity", "Debt-to-equity", "Leverage", "multiple",
     "Debt per dollar of shareholder equity. A higher multiple indicates greater financial leverage."),
)
POSITIVE_MULTIPLES = {"trailingPE", "priceToSalesTrailing12Months", "enterpriseToEbitda"}
MIN_PEERS = 5


def sample_fundamentals(stock):
    """Use the same deterministic inputs in stock research and the companion."""
    seed = stock.get("sampleRank", stock["rank"]) % 19
    price_to_sales = 3 + seed * .38
    margin = .09 + seed * .008
    roe = .12 + seed * .007
    return {
        "trailingPE": 18 + seed,
        "priceToSalesTrailing12Months": price_to_sales,
        "enterpriseToEbitda": 12 + seed * .7,
        "revenueGrowth": (seed + 2) / 100,
        "profitMargins": margin,
        "returnOnEquity": roe,
        "fcfYield": margin * 1.07 / price_to_sales,
        "dividendYield": .016 if seed % 3 else 0,
        "debtToEquity": 100 * .27 * roe / margin,
    }


def normalized_ratio(key, raw):
    if not isinstance(raw, (int, float)) or not isfinite(raw):
        return None
    if (key in POSITIVE_MULTIPLES and raw <= 0) or (key in {"debtToEquity", "dividendYield"} and raw < 0):
        return None
    return raw / 100 if key == "debtToEquity" else raw


def ratio_analysis(stock, universe):
    sample = stock["source"] == "Sample"
    stale = bool(stock.get("stale") or stock.get("fundamentalsStale"))
    metrics = sample_fundamentals(stock) if sample else stock.get("metrics", {})
    peer_metrics = []
    for peer in universe:
        if (peer["ticker"] == stock["ticker"] or peer["sector"] != stock["sector"]
                or peer["source"] != stock["source"] or peer.get("stale") or peer.get("fundamentalsStale")):
            continue
        values = sample_fundamentals(peer) if sample else peer.get("metrics", {})
        if not sample and peer.get("capEstimated"):
            values = {**values, "fcfYield": None}
        peer_metrics.append(values)

    rows = []
    for key, name, group, unit, note in RATIOS:
        value = normalized_ratio(key, metrics.get(key))
        source = "Sample · Estimated" if sample else stock["source"]
        if not sample and key == "fcfYield" and stock.get("capEstimated"):
            source = "Estimated"
        if value is None:
            # An unusable observed multiple (for example a negative P/E) isn't a missing observation.
            if metrics.get(key) is None:
                value = normalized_ratio(key, stock.get("factorEstimates", {}).get(key))
            source = "Estimated" if value is not None else "Unavailable"
        observed_peers = [ratio for peer in peer_metrics if (ratio := normalized_ratio(key, peer.get(key))) is not None]
        reference = median(observed_peers) if len(observed_peers) >= MIN_PEERS else None
        comparison = "Unavailable"
        if value is not None:
            if source == "Estimated":
                comparison = "Estimate · no comparison"
            elif stale:
                comparison = "Stale · no comparison"
            elif reference is None:
                comparison = "Too few sector peers"
            elif round(value, 4 if unit == "percent" else 2) == round(reference, 4 if unit == "percent" else 2):
                comparison = "At sector median"
            else:
                comparison = "Above sector median" if value > reference else "Below sector median"

        rows.append({
            "key": key, "name": name, "group": group, "unit": unit, "value": value, "source": source,
            "median": reference, "peerCount": len(observed_peers), "comparison": comparison, "note": note,
        })

    as_of = None if sample else stock.get("fundamentalsAsOf")
    return {"ticker": stock["ticker"], "sector": stock["sector"], "asOf": as_of, "stale": stale, "ratios": rows}


def format_ratio(value, unit):
    if value is None:
        return "Unavailable"
    return f"{value:.2%}" if unit == "percent" else f"{value:.2f}×"
