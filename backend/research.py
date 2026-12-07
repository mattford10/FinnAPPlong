"""Stock research and market events with per-dataset provenance."""
import logging
import math
import os
import re
from datetime import date, timedelta, datetime, timezone
from urllib.parse import urlsplit

from .engine import WEIGHTS, close_metrics, sample_history
from .market import cached, chart, finite, statements, stocks, yahoo
from .storage import connection

log = logging.getLogger(__name__)
LABELS = {
    "revenueGrowth":"Revenue growth", "earningsGrowth":"Earnings growth",
    "profitMargins":"Profit margin", "fcfYield":"Free cash flow yield",
    "returnOnEquity":"Return on equity", "debtToEquity":"Debt-to-equity",
    "trailingPE":"Price-to-earnings", "priceToSalesTrailing12Months":"Price-to-sales",
    "enterpriseToEbitda":"EV/EBITDA", "momentum":"Six-month momentum",
    "recommendationMean":"Analyst consensus", "technical":"20-session trend",
    "volatility":"Annualized volatility", "sharpe":"Sharpe ratio",
}

def enabled():
    mode = os.getenv("MARKET_MODE", "auto")
    return mode == "yahoo" or mode == "auto" and any(s["source"] == "Yahoo Finance" for s in stocks())

def ohlc(ticker, anchor_price):
    end = date(2025,12,31)
    data = sample_history(ticker,end-timedelta(days=366),end,anchor_price)
    output = []
    previous = None
    for i, (day, close) in enumerate(data.items()):
        open_ = previous if previous is not None else close
        width = .002 + .006 * abs(math.sin(i * .545))
        output.append(dict(time=day,open=round(open_,2),high=round(max(open_,close)*(1+width),2),
                           low=round(min(open_,close)*(1-width),2),close=round(close,2),adjusted=close,volume=None))
        previous = close
    return output

def stored_bars(ticker):
    with connection() as execute:
        rows = execute("""SELECT day AS time,open,high,low,close,adjusted_close AS adjusted,volume
                          FROM historical_prices WHERE ticker=? ORDER BY day DESC LIMIT 270""", (ticker,)).fetchall()
    return [dict(row, time=str(row["time"])) for row in reversed(rows)]

def research_data(symbol):
    yf = yahoo()

    def download():
        ticker = yf.Ticker(symbol)
        def load(action, default):
            try:
                return action()
            except Exception as exc:
                log.info("Research data unavailable for %s (%s)", symbol, type(exc).__name__)
                return default
        earnings = load(lambda: ticker.get_earnings_dates(limit=12), None)
        events = []
        if earnings is not None:
            for day,row in earnings.iterrows():
                events.append({"date":str(day.date()),"actual":finite(row.get("Reported EPS")),
                               "estimate":finite(row.get("EPS Estimate")),"surprise":finite(row.get("Surprise(%)"))})
        dividends = load(lambda: ticker.dividends.tail(20), None)
        payouts = [{"date":str(d.date()),"amount":float(value)} for d,value in dividends.items()] if dividends is not None else []
        recommendations = load(lambda: ticker.recommendations, None)
        analysts = []
        if recommendations is not None and not recommendations.empty:
            for _, row in recommendations.iterrows():
                analysts.append({"period":str(row["period"]),**{key:finite(row.get(key)) for key in ("strongBuy","buy","hold","sell","strongSell")}})
        return {"financials":{"income":load(lambda: statements(ticker.income_stmt), {}),
                              "balance":load(lambda: statements(ticker.balance_sheet), {}),
                              "cashflow":load(lambda: statements(ticker.cashflow), {})},
                "earnings":events,"dividends":payouts,"analysts":analysts}
    return cached(f"equity:research:v2:{symbol}",download,3600)

def detail(stock):
    sample = stock["source"] == "Sample"
    ticker = stock["ticker"]
    bars = ohlc(ticker,stock["price"]) if sample else stored_bars(ticker)
    if len(bars) < 2 and not sample:
        try:
            bars = chart(ticker)
        except Exception:
            bars = []
    metrics = stock.get("metrics",{})
    factors = stock.get("factors", {})
    technicals = close_metrics({b["time"]:b["adjusted"] for b in bars}) if len(bars)>1 else {}
    if bars:
        if len(bars) >= 20:
            technicals["sma20"] = sum(b["close"] for b in bars[-20:])/20
        if len(bars) >= 50:
            technicals["sma50"] = sum(b["close"] for b in bars[-50:])/50
        if len(bars) >= 15:
            changes = [b["adjusted"]-a["adjusted"] for a,b in zip(bars,bars[1:])]
            up = sum(max(0,v) for v in changes[:14])/14
            down = sum(max(0,-v) for v in changes[:14])/14
            for v in changes[14:]:
                up = (13*up + max(0,v))/14
                down = (13*down + max(0,-v))/14
            technicals["rsi14"] = 100*up/(up+down) if up+down else 50
        technicals["historicalReturn"] = bars[-1]["adjusted"]/bars[0]["adjusted"]-1
    if sample:
        seed = stock["rank"] % 19
        financials={"income":{},"balance":{},"cashflow":{}}
        for i in range(4):
            year = str(2025-i)+"-12-31"
            revenue = stock["cap"]*1e9/(3 + seed*.38) / (1+(seed+2)/100)**i
            profit = revenue*(.09+seed*.008)
            financials["income"][year]={"Total Revenue":revenue,"Net Income":profit}
            financials["balance"][year]={"Total Assets":revenue*.9,"Total Debt":revenue*.27}
            financials["cashflow"][year]={"Operating Cash Flow":profit*1.41,"Free Cash Flow":profit*1.07}
        eps=stock["price"]/(18+seed)
        dividends=[{"date":f"2025-{month:02}-12","amount":round(stock["price"]*.004,2)} for month in (12,9,6,3)] if seed%3 else []
        details={"financials":financials,
                 "earnings":[{"date":f"2025-{month:02}-22","actual":round(eps*(.22+i*.011),2),
                              "estimate":round(eps*(.22+i*.009),2),"surprise":None}
                             for i,month in enumerate((2,5,8,11))],
                 "dividends":dividends,
                 "analysts":[{"period":"0m","strongBuy":4+seed//2,"buy":7+seed//2,"hold":5,"sell":1,"strongSell":0}]}
        metrics={"trailingPE":18+seed,"priceToSalesTrailing12Months":3+seed*.38,"enterpriseToEbitda":12+seed*.7,
                 "revenueGrowth":(seed+2)/100,"profitMargins":.09+seed*.008,"returnOnEquity":.12+seed*.007,
                 "dividendYield":.016 if dividends else 0,**technicals}
        strengths=["Illustrative score and trading history."]
        weaknesses=["Sample observations cannot establish investable performance."]
        outlook="Illustrative only. Live fundamentals and analyst coverage are required to assess growth."
    else:
        details=research_data(ticker)
        observed = sorted(((key,value) for key,value in factors.items() if metrics.get(key) is not None),
                          key=lambda item:item[1],reverse=True)
        strengths=[f"{LABELS.get(key,key)} ranks in the {value}th percentile." for key,value in observed[:3] if value>=60]
        weaknesses=[f"{LABELS.get(key,key)} ranks in the {value}th percentile." for key,value in list(reversed(observed))[:3] if value<=40]
        rates=[f"{LABELS[key].lower()} of {metrics[key]*100:.1f}%" for key in ("revenueGrowth","earningsGrowth") if metrics.get(key) is not None]
        outlook=f"Reported results show {' and '.join(rates)}. Forward growth remains uncertain." if rates else "Reported growth metrics are unavailable."
    valuation = dict(metrics)
    if not sample:
        valuation.update(stock.get("factorEstimates",{}))
    return {"stock":stock,"bars":bars,**details,"technicals":technicals,"valuation":valuation,
            "summary":f"{ticker} has a composite score of {stock['score']}/100 and a model rating of {stock['rating']}. {outlook}",
            "strengths":strengths,"weaknesses":weaknesses,"outlook":outlook,
            "source":"Sample · Estimated" if sample else stock["source"],
            "estimated":list(metrics) if sample else stock.get("estimated",[])}

SAMPLE_NEWS = [
    {"title":"How monetary policy affects stock and bond prices","source":"Federal Reserve","url":"https://www.federalreserve.gov/monetarypolicy.htm"},
    {"title":"Understanding diversification and asset allocation","source":"Investor.gov","url":"https://www.investor.gov/introduction-investing/getting-started/asset-allocation"},
    {"title":"Exploring the Consumer Price Index","source":"U.S. Bureau of Labor Statistics","url":"https://www.bls.gov/cpi/"},
]
def news():
    def download():
        yf = yahoo()
        rows = []
        try:
            for item in yf.Ticker("SPY").get_news(count=12):
                row=item.get("content",item)
                url=(row.get("canonicalUrl") or {}).get("url") or row.get("link") or ""
                if urlsplit(url).scheme not in ("https","http") or not urlsplit(url).netloc or not row.get("title"):
                    continue
                rows.append({"title":row["title"],"source":(row.get("provider") or {}).get("displayName", "Yahoo Finance"),
                             "url":url,"published":row.get("pubDate"),"provenance":"Yahoo Finance"})
        except Exception as exc:
            log.info("Yahoo market news unavailable (%s)",type(exc).__name__)
        return rows
    return (cached("equity:news:v2",download,600) if enabled() else []) or [
        dict(item,published=None,provenance="Reference") for item in SAMPLE_NEWS]

FRED_RELEASES = {"10":("Consumer Price Index","High"), "50":("Employment Situation","High"),
                 "53":("Gross Domestic Product","High"),"323":("Federal Open Market Committee Statement","High")}

BLS_CALENDAR_URL = "https://www.bls.gov/schedule/news_release/bls.ics"
BLS_RELEASES = {
    "Consumer Price Index":"High","Producer Price Index":"High","Employment Situation":"High",
    "Job Openings and Labor Turnover Survey":"Medium","Employment Cost Index":"Medium",
    "Productivity and Costs":"Medium","Real Earnings":"Medium",
}

def bls_calendar(today, end):
    import httpx
    try:
        response = httpx.get(BLS_CALENDAR_URL,timeout=8)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        log.info("BLS calendar unavailable (%s)",type(exc).__name__)
        return []
    text = re.sub(r"\r?\n[ \t]","",response.text)
    events = []
    for event in text.split("BEGIN:VEVENT")[1:]:
        name = re.search(r"^SUMMARY:([^\r\n]+)",event,re.MULTILINE)
        start = re.search(r"^DTSTART(?:;[^:\r\n]+)?:(\d{8})(?:T(\d{4})\d{2})?",event,re.MULTILINE)
        if not name or name[1] not in BLS_RELEASES or not start:
            continue
        try:
            day = datetime.strptime(start[1],"%Y%m%d").date()
        except ValueError:
            continue
        if today <= day <= end:
            release_time = start[2]
            events.append({"date":day.isoformat(),"event":name[1],"country":"US","importance":BLS_RELEASES[name[1]],
                           "source":"U.S. Bureau of Labor Statistics","url":BLS_CALENDAR_URL,
                           "time":f"{release_time[:2]}:{release_time[2:]} ET" if release_time else None})
    return events

def calendar():
    key = os.getenv("FRED_API_KEY")
    today = datetime.now(timezone.utc).date()
    end = today + timedelta(days=45)
    def download_fred():
        import httpx
        try:
            response = httpx.get("https://api.stlouisfed.org/fred/releases/dates", params={
                "api_key":key,"file_type":"json","realtime_start":today.isoformat(),
                "realtime_end":end.isoformat(),
                "include_release_dates_with_no_data":"true","limit":1000,
            }, timeout=8)
            response.raise_for_status()
            rows = response.json().get("release_dates",[])
        except (httpx.HTTPError, ValueError):
            log.warning("FRED calendar unavailable")
            return []
        return [{"date":row["date"],"event":FRED_RELEASES[str(row["release_id"])][0],
                 "country":"US","importance":FRED_RELEASES[str(row["release_id"])][1],"source":"FRED"}
                for row in rows if str(row.get("release_id")) in FRED_RELEASES]
    actual = {}
    if os.getenv("MARKET_MODE") != "sample":
        fred = cached("equity:calendar:fred:v2",download_fred,3600) if key else []
        bls = cached("equity:calendar:bls:v1",lambda:bls_calendar(today,end),3600)
        actual = {(row["date"],row["event"]):row for row in fred+bls}
    return sorted(actual.values(),key=lambda row:(row["date"],row["event"])) or [{"date":(today+timedelta(days=offset)).isoformat(),"event":name,"country":"US","importance":impact,
                        "source":"Sample · Illustrative date"} for offset,(name,impact) in enumerate(FRED_RELEASES.values(),3)]
