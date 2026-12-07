import json
import logging
import math
import os
import time
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from threading import Lock
from tempfile import TemporaryDirectory
from collections import OrderedDict

from .engine import UNIVERSE, WEIGHTS, close_metrics, sample_stocks, score_stocks
from .storage import connection, init

log = logging.getLogger(__name__)
INDEX_TICKERS = {"SPX":"^GSPC", "IXIC":"^IXIC", "DJI":"^DJI", "VIX":"^VIX"}
YAHOO_LOCK = Lock()

@lru_cache
def cache():
    if url := os.getenv("REDIS_URL"):
        from redis import Redis
        return Redis.from_url(url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)
    return None

@lru_cache
def yahoo_runtime():
    import yfinance as yf
    scratch = TemporaryDirectory(prefix="equitylens-yahoo-")
    yf.set_tz_cache_location(os.getenv("YAHOO_CACHE_DIR") or scratch.name)
    yf.config.debug.hide_exceptions = False
    return yf, scratch

def yahoo():
    with YAHOO_LOCK:
        return yahoo_runtime()[0]

LOCAL_CACHE = OrderedDict()
LOCAL_LOCK = Lock()

def cached(key, build, ttl=300):
    now = time.monotonic()
    with LOCAL_LOCK:
        entry = LOCAL_CACHE.get(key)
        if entry and entry[0] > now:
            LOCAL_CACHE.move_to_end(key)
            return json.loads(entry[1])
    try:
        redis = cache()
        if redis is not None and (value := redis.get(key)):
            return json.loads(value)
    except Exception:
        log.warning("Redis read failed", exc_info=True)
        redis = None
    value = build()
    payload = json.dumps(value,allow_nan=False)
    if redis is not None:
        try:
            redis.setex(key, ttl, payload)
        except Exception:
            log.warning("Redis write failed", exc_info=True)
    elif len(payload) <= 512_000:
        with LOCAL_LOCK:
            LOCAL_CACHE[key] = (now + ttl, payload)
            LOCAL_CACHE.move_to_end(key)
            if len(LOCAL_CACHE) > 128:
                LOCAL_CACHE.popitem(last=False)
    return value

def stored_snapshots(execute):
    rows = execute("SELECT payload FROM stocks WHERE payload IS NOT NULL").fetchall()
    records = (json.loads(row["payload"]) for row in rows)
    return {record["ticker"]: record for record in records if record["ticker"] in UNIVERSE}

def stocks():
    if os.getenv("MARKET_MODE", "auto") == "sample":
        return sample_stocks()

    def read():
        with connection() as execute:
            live = stored_snapshots(execute)
        fallback = sample_stocks()
        if not live:
            return fallback
        out = sorted(live.values(),key=lambda s:s["rank"])
        for stock in fallback:
            if stock["ticker"] not in live:
                stock["sampleRank"] = stock["rank"]
                stock["rank"] = len(out)+1
                out.append(stock)
        return out
    result = cached("equity:stocks:v1", read, 180)
    cutoff = (date.today()-timedelta(days=7)).isoformat()
    for stock in result:
        stock["stale"] = stock["source"] == "Yahoo Finance" and stock.get("asOf","") < cutoff
        if stock["source"] == "Yahoo Finance":
            stock["fundamentalsStale"] = (stock.get("fundamentalsAsOf") or "") < cutoff
    return result

def chart(symbol, start=None, end=None):
    yf = yahoo()
    key = f"equity:chart:v1:{symbol}:{start}:{end}"
    def download():
        kwargs = {"start":start, "end":end} if start else {"period":"1y"}
        hist = yf.Ticker(symbol).history(**kwargs, auto_adjust=False, actions=False, timeout=8)
        result = []
        for d, row in hist.iterrows():
            values = [finite(row.get(k)) for k in ("Open","High","Low","Close","Adj Close","Volume")]
            if any(v is None or v<=0 for v in values[:5]):
                continue
            result.append(dict(zip(("time","open","high","low","close","adjusted","volume"),
                                   [d.date().isoformat(),*values])))
        return result
    return cached(key, download, 1800)

def finite(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None

def statements(frame):
    if frame is None or frame.empty:
        return {}
    return {str(column.date()): {str(key): v for key,value in frame[column].items() if (v:=finite(value)) is not None}
            for column in frame.columns[:8]}

def index_data():
    def build():
        output=[]
        for symbol,ticker in INDEX_TICKERS.items():
            try:
                rows=chart(ticker)
                if len(rows)<2:
                    return []
                tail=[row["close"] for row in rows[-12:]]
                delta=max(tail)-min(tail) or 1
                output.append(dict(symbol=symbol,value=tail[-1],change=100*(tail[-1]/tail[-2]-1),
                                   points=[20-(p-min(tail))*18/delta for p in tail],asOf=rows[-1]["time"]))
            except Exception:
                return []
        return output
    return cached("equity:indices:v1",build,300)

def provider_metrics(info, latest_price):
    cap = finite(info.get("marketCap"))
    shares = finite(info.get("sharesOutstanding"))
    cap_estimated = cap is None and shares is not None and shares > 0
    if cap_estimated:
        cap = shares * latest_price
    metrics = {key:finite(info.get(key)) for key in (*WEIGHTS, "freeCashflow")}
    yield_fraction = finite(info.get("trailingAnnualDividendYield"))
    quoted_yield = finite(info.get("dividendYield"))
    metrics["dividendYield"] = yield_fraction if yield_fraction is not None else (quoted_yield/100 if quoted_yield is not None else None)
    if cap and (fcf := metrics["freeCashflow"]) is not None:
        metrics["fcfYield"] = fcf/cap
    for ratio in ("trailingPE","enterpriseToEbitda","priceToSalesTrailing12Months"):
        if metrics[ratio] is not None and metrics[ratio] <= 0:
            metrics[ratio] = None
    return cap/1e9 if cap else None, cap_estimated, metrics

def persist_bars(execute, ticker, bars):
    for offset in range(0,len(bars),100):
        batch = bars[offset:offset+100]
        placeholders = ",".join(["(?,?,?,?,?,?,?,?)"] * len(batch))
        args = tuple(value for bar in batch for value in (
            ticker, bar["time"], bar["open"], bar["high"], bar["low"], bar["close"], bar["adjusted"], int(bar["volume"] or 0),
        ))
        execute("INSERT INTO historical_prices VALUES " + placeholders +
                """ ON CONFLICT(ticker,day) DO UPDATE SET open=excluded.open,high=excluded.high,low=excluded.low,
                close=excluded.close,adjusted_close=excluded.adjusted_close,volume=excluded.volume""", args)

def refresh():
    """One idempotent cron invocation. Keep previous records after provider failures."""
    yf = yahoo()
    init()
    updated = []
    history = {}
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    alert_cutoff = (now.date() - timedelta(days=4)).isoformat()
    ranking_cutoff = (now.date() - timedelta(days=7)).isoformat()
    failures = 0
    with connection() as execute:
        previous = stored_snapshots(execute)
    for number,item in enumerate(UNIVERSE.values(),1):
        if number % 25 == 0:
            log.info("Refreshing security %d of %d (%d accepted)",number,len(UNIVERSE),len(updated))
        symbol = item["ticker"]
        try:
            bars = chart(symbol)
            if len(bars) < 2:
                raise ValueError("insufficient history")
        except Exception as exc:
            failures += 1
            log.warning("Refresh skipped %s (%s)", symbol, type(exc).__name__)
            if failures >= 8:
                break
            continue
        failures = 0
        old = previous.get(symbol,{})
        if bars[-1]["time"] < old.get("asOf",""):
            log.info("Keeping newer stored price for %s",symbol)
            continue
        try:
            info = yf.Ticker(symbol).get_info()
            if not info:
                raise ValueError("empty company metadata")
        except Exception as exc:
            log.warning("Refreshing %s price without updated fundamentals (%s)", symbol, type(exc).__name__)
            cap = old.get("cap")
            cap_estimated = old.get("capEstimated",False)
            fundamentals_as_of = old.get("fundamentalsAsOf",old.get("refreshedAt"))
            metrics = dict(old.get("metrics",{}))
        else:
            cap, cap_estimated, metrics = provider_metrics(info,bars[-1]["close"])
            fundamentals_as_of = stamp
        metrics.update(close_metrics({b["time"]:b["adjusted"] for b in bars}))
        updated.append(dict(item, price=bars[-1]["close"], change=100*(bars[-1]["close"]/bars[-2]["close"]-1),
                            cap=cap, score=0, source="Yahoo Finance", metrics=metrics, factors={}, estimated=[],
                            asOf=bars[-1]["time"], refreshedAt=stamp, capEstimated=cap_estimated,
                            fundamentalsAsOf=fundamentals_as_of))
        history[symbol] = bars
        time.sleep(.2)
    if not updated:
        raise RuntimeError("Yahoo Finance supplied no usable stock records")
    with connection() as execute:
        merged = stored_snapshots(execute)
        for stock in updated:
            current = merged.get(stock["ticker"])
            if current is None or current["asOf"] <= stock["asOf"]:
                merged[stock["ticker"]] = stock
            else:
                history.pop(stock["ticker"],None)
        fresh = [s for s in merged.values() if s["asOf"] >= ranking_cutoff]
        stale = [s for s in merged.values() if s["asOf"] < ranking_cutoff]
        # Stale quotes retain their own scores and never enter the current peer distribution.
        unseen = [s for s in stale if not s.get("rating")]
        if unseen:
            score_stocks(unseen)
        ranked = score_stocks(fresh) + sorted(stale,key=lambda s:(-s["score"],s["ticker"]))
        for rank, stock in enumerate(ranked,1):
            stock["rank"] = rank
            ticker = stock["ticker"]
            payload = json.dumps(stock, allow_nan=False)
            execute("UPDATE stocks SET market_cap=?, price=?, payload=?, updated_at=? WHERE ticker=?",
                    (stock["cap"],stock["price"],payload,stock.get("refreshedAt",stamp),ticker))
            if stock["asOf"] >= ranking_cutoff:
                execute("""INSERT INTO rankings VALUES(?,?,?,?,?,?) ON CONFLICT(ticker,as_of) DO UPDATE SET
                        score=excluded.score,rank=excluded.rank,rating=excluded.rating,payload=excluded.payload""",
                        (ticker,now.date().isoformat(),stock["score"],rank,stock["rating"],payload))
            if ticker in history:
                persist_bars(execute,ticker,history[ticker])
                if stock["asOf"] >= alert_cutoff:
                    execute("""UPDATE alerts SET triggered_at=CURRENT_TIMESTAMP WHERE ticker=? AND triggered_at IS NULL
                               AND ((direction='above' AND threshold<=?) OR (direction='below' AND threshold>=?))""",
                            (ticker,stock["price"],stock["price"]))
    with LOCAL_LOCK:
        LOCAL_CACHE.pop("equity:stocks:v1", None)
    try:
        if (redis := cache()) is not None:
            redis.delete("equity:stocks:v1")
    except Exception:
        log.warning("Snapshot committed. Redis invalidation failed.",exc_info=True)
    return len(history)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(f"Updated {refresh()} securities")
