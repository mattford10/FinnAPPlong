"""Versioned entry points for EquityLens market analytics and account state."""
from contextlib import asynccontextmanager
from datetime import date, timedelta
import json
import logging
import math
import os
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from . import auth, engine, market, research
from .ratios import ratio_analysis
from .storage import connection, init

log = logging.getLogger(__name__)
Profile = Literal["Conservative", "Moderate", "Aggressive"]
Benchmark = Literal["S&P 500", "Nasdaq", "Dow Jones"]
User = Annotated[dict, Depends(auth.require_user)]
Symbol = Annotated[str, Field(min_length=1, max_length=12)]
FiniteWeight = Annotated[float, Field(gt=0, le=100, allow_inf_nan=False)]
api = APIRouter(prefix="/api")
api.include_router(auth.router)

@asynccontextmanager
async def lifespan(_app):
    if os.getenv("APP_ENV") == "production":
        missing = [name for name in ("DATABASE_URL", "REDIS_URL", "APP_ORIGIN") if not os.getenv(name)]
        if missing:
            raise RuntimeError("Missing production configuration: " + ", ".join(missing))
        origin = urlsplit(os.environ["APP_ORIGIN"])
        if origin.scheme != "https" or not origin.netloc or origin.path not in ("", "/") or origin.query or origin.fragment:
            raise RuntimeError("APP_ORIGIN must be an HTTPS origin.")
    init()
    yield

app = FastAPI(title="EquityLens API", version="1.0.0", lifespan=lifespan,
              docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")

@app.middleware("http")
async def request_policy(request: Request, call_next):
    if request.method in ("POST","PUT","PATCH","DELETE"):
        origin = request.headers.get("origin")
        trusted = {v.rstrip("/") for v in (os.getenv("APP_ORIGIN", ""), str(request.base_url)) if v}
        if os.getenv("APP_ENV") != "production":
            trusted.update({"http://localhost:3000", "http://127.0.0.1:3000"})
        site = request.headers.get("sec-fetch-site")
        if site == "cross-site" or (site == "same-site" and not origin) or (origin and origin.rstrip("/") not in trusted):
            return JSONResponse(status_code=403,content={"detail":"Request origin is not allowed."})
    response = await call_next(request)
    private_paths = ("/api/auth","/api/watchlist","/api/alerts","/api/backtests","/api/portfolios")
    if request.url.path.startswith(private_paths) and not request.url.path.startswith("/api/portfolios/model"):
        response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

@api.get("/health", tags=["system"])
def health():
    try:
        with connection() as execute:
            execute("SELECT 1").fetchone()
        if os.getenv("APP_ENV") == "production":
            redis = market.cache()
            if redis is None or not redis.ping():
                raise RuntimeError("Redis is not ready.")
    except Exception as exc:
        log.warning("Backend health check failed (%s)",type(exc).__name__)
        return JSONResponse(status_code=503,content={"status":"unavailable"})
    return {"status":"ok"}

@api.get("/market/status", tags=["market"])
def market_status():
    rows = market.stocks()
    live = [s for s in rows if s["source"] == "Yahoo Finance"]
    latest = max((s["asOf"] for s in live if s.get("asOf")), default=None)
    today = date.today()
    fresh = sum(s.get("asOf", "") >= (today-timedelta(days=7)).isoformat() for s in live)
    return {"universe":len(rows), "liveCount":len(live), "sampleCount":len(rows)-len(live),
            "freshCount":fresh, "staleCount":len(live)-fresh, "asOf":latest,
            "source":"Yahoo Finance" if live else "Sample"}

@api.get("/stocks", tags=["stocks"])
@api.get("/rankings", tags=["stocks"])
def list_stocks():
    return market.stocks()

@api.get("/stocks/{ticker}/ratios", tags=["stocks"])
def stock_ratios(ticker: str):
    rows = market.stocks()
    stock = next((row for row in rows if row["ticker"] == ticker.upper()), None)
    if stock is None:
        raise HTTPException(404, "Stock is outside the tracked universe.")
    return ratio_analysis(stock, rows)

@api.get("/stocks/{ticker}", tags=["stocks"])
def stock_detail(ticker: str, request: Request):
    stock = next((s for s in market.stocks() if s["ticker"]==ticker.upper()), None)
    if stock is None:
        raise HTTPException(404, "Stock is outside the tracked universe.")
    if stock["source"] != "Sample":
        auth.throttle(request,"research",25)
    return research.detail(stock)

@api.get("/market/indices", tags=["market"])
def indices():
    if not research.enabled():
        return []
    return market.index_data()

@api.get("/market/news", tags=["market"])
def news():
    return research.news()

@api.get("/market/calendar", tags=["market"])
def calendar():
    return research.calendar()

@api.get("/market/commentary", tags=["market"])
def commentary():
    rows = [s for s in market.stocks() if s["source"] == "Yahoo Finance"]
    cutoff = (date.today()-timedelta(days=7)).isoformat()
    recent = [s for s in rows if s.get("asOf","") >= cutoff]
    use_sample = not recent
    if use_sample:
        recent = engine.sample_stocks()
    measured = [s for s in recent if s.get("change") is not None]
    leaders = sorted(measured,key=lambda s:s["change"],reverse=True)
    positive = sum(s["change"]>0 for s in measured)
    sector_moves = {}
    for row in measured:
        sector_moves.setdefault(row["sector"],[]).append(row["change"])
    sector_changes = sorted([{"sector":k,"change":round(sum(v)/len(v),2)} for k,v in sector_moves.items()],
                            key=lambda item:item["change"],reverse=True)
    prefix = "In the illustrative sample" if use_sample else "Among recently priced stocks in the tracked universe"
    summary = f"{prefix}, {positive} of {len(measured)} stocks advanced in their latest session."
    if sector_changes:
        first = sector_changes[0]
        summary += f" {first['sector']} led the equal-weighted sector moves ({first['change']:+.2f}%)."
    return {"summary":summary,"sectors":sector_changes,"leaders":leaders[:5],"laggards":leaders[-5:][::-1],
            "source":"Sample" if use_sample else "Yahoo Finance"}

@api.get("/portfolios/model/{profile}", tags=["portfolios"])
def portfolio_model(profile: Profile):
    return engine.model_portfolio(profile,[s for s in market.stocks() if not s.get("stale")],date.today())

class PortfolioItem(BaseModel):
    ticker: Symbol
    weight: FiniteWeight

class PortfolioCreate(BaseModel):
    name: Annotated[str, Field(min_length=1,max_length=100)]
    allocation: Annotated[list[PortfolioItem], Field(min_length=1,max_length=30)]

    @model_validator(mode="after")
    def validate_allocation(self):
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Enter a name for the portfolio.")
        validate_weights({item.ticker:item.weight for item in self.allocation},len(self.allocation))
        return self

def validate_weights(weights,count):
    if len(weights) != count or any(symbol not in engine.UNIVERSE for symbol in weights):
        raise ValueError("Choose unique tickers from the tracked stock universe.")
    if math.fsum(weights.values()) <= 0:
        raise ValueError("Portfolio weights must be positive.")

@api.get("/portfolios", tags=["portfolios"])
def saved_portfolios(user: User):
    with connection() as execute:
        rows = execute("SELECT id,name,payload,created_at FROM portfolios WHERE user_id=? ORDER BY created_at DESC LIMIT 100",
                       (user["id"],)).fetchall()
    return [dict(id=row["id"],name=row["name"],created_at=row["created_at"],**json.loads(row["payload"])) for row in rows]

@api.post("/portfolios", status_code=201, tags=["portfolios"])
def save_portfolio(body: PortfolioCreate,user: User):
    portfolio_id = str(uuid4())
    total = sum(item.weight for item in body.allocation)
    allocation = [dict(ticker=item.ticker,weight=round(item.weight*100/total,6)) for item in body.allocation]
    with connection() as execute:
        row = execute("INSERT INTO portfolios(id,user_id,name,payload) VALUES(?,?,?,?) RETURNING created_at",
                      (portfolio_id,user["id"],body.name,json.dumps({"allocation":allocation}))).fetchone()
    return {"id":portfolio_id,"name":body.name,"allocation":allocation,"created_at":row["created_at"]}

@api.delete("/portfolios/{portfolio_id}", tags=["portfolios"])
def delete_portfolio(portfolio_id: str,user: User):
    with connection() as execute:
        removed = execute("DELETE FROM portfolios WHERE id=? AND user_id=? RETURNING id",(portfolio_id,user["id"])).fetchone()
    if not removed:
        raise HTTPException(404,"Portfolio was not found.")
    return {"ok":True}

class Rebalance(BaseModel):
    profile: Profile
    weights: Annotated[dict[Symbol,FiniteWeight], Field(min_length=1,max_length=30)]

@api.post("/portfolios/rebalance",tags=["portfolios"])
def rebalance(body: Rebalance):
    try:
        validate_weights(body.weights,len(body.weights))
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    model = portfolio_model(body.profile)
    target = {item["ticker"]:item["weight"] for item in model["allocation"]}
    total = math.fsum(body.weights.values())
    shifts = []
    for ticker in sorted(set(target)|set(body.weights)):
        current = 100*body.weights.get(ticker,0)/total
        desired = target.get(ticker,0)
        delta = desired-current
        shifts.append({"ticker":ticker,"current":round(current,2),"target":round(desired,2),"change":round(delta,2),
                       "action":"Increase" if delta>.5 else "Reduce" if delta<-.5 else "Maintain"})
    return {"profile":body.profile,"source":model["source"],"changes":sorted(shifts,key=lambda s:abs(s["change"]),reverse=True),
            "risk":model["risk"],"expected":model["expected"]}

class BacktestCreate(BaseModel):
    start: date
    end: date
    profile: Profile | None = None
    weights: Annotated[dict[Symbol,FiniteWeight], Field(min_length=1,max_length=30)] | None = None
    initial: float = Field(default=10000,ge=100,le=1_000_000_000,allow_inf_nan=False)
    frequency: Literal["monthly","quarterly","none"] = "quarterly"
    fee_bps: float = Field(default=5,ge=0,le=250,allow_inf_nan=False)
    risk_free: float = Field(default=.02,ge=-.1,le=.3,allow_inf_nan=False)
    source: Literal["sample","yahoo"] = "sample"
    benchmarks: Annotated[list[Benchmark],Field(max_length=3)] = Field(default_factory=lambda:list(engine.BENCHMARKS))

    @model_validator(mode="after")
    def valid_dates_and_weights(self):
        if self.start >= self.end or self.start < date(2000,1,1) or self.end > date.today():
            raise ValueError("Choose a start before the end, between January 1, 2000 and today.")
        if (self.end-self.start).days > 366*20:
            raise ValueError("The maximum backtest range is 20 years.")
        if self.weights and self.profile:
            raise ValueError("Choose a preset profile or custom weights.")
        if self.weights:
            validate_weights(self.weights,len(self.weights))
        return self

def real_history(ticker,start,end):
    with connection() as execute:
        rows = execute("""SELECT day,adjusted_close FROM historical_prices WHERE ticker=?
                       AND day BETWEEN ? AND ? ORDER BY day""",
                       (ticker,start.isoformat(),end.isoformat())).fetchall()
    if rows and str(rows[0]["day"]) <= (start+timedelta(days=5)).isoformat() and str(rows[-1]["day"]) >= (end-timedelta(days=5)).isoformat():
        return {str(row["day"]):row["adjusted_close"] for row in rows if row["adjusted_close"]>0}
    return {bar["time"]:bar["adjusted"] for bar in market.chart(ticker,start.isoformat(),(end+timedelta(days=1)).isoformat())}

@api.post("/backtests", tags=["backtesting"])
def run_backtest(body: BacktestCreate, request: Request):
    auth.throttle(request,"backtest:"+body.source,5 if body.source=="yahoo" else 30)
    profile = body.profile or "Moderate"
    weights = body.weights or engine.preset_weights(profile)
    benchmarks = {key:engine.BENCHMARKS[key] for key in dict.fromkeys(body.benchmarks)}
    symbols = set(weights)|set(benchmarks.values())
    if body.source == "yahoo" and os.getenv("MARKET_MODE") == "sample":
        raise HTTPException(503,"Market history is disabled in sample mode.")
    if body.source == "yahoo" and len(weights)>15:
        raise HTTPException(422,"Yahoo Finance backtests support up to 15 positions per run.")
    try:
        histories = {ticker:engine.sample_history(ticker,body.start,body.end) if body.source=="sample"
                     else real_history(ticker,body.start,body.end) for ticker in sorted(symbols)}
    except Exception as exc:
        log.info("Backtest data unavailable (%s)",type(exc).__name__)
        raise HTTPException(503,"Yahoo Finance history is unavailable. Retry later or select the labeled sample source.") from exc
    try:
        result = engine.backtest(histories,weights,benchmarks,body.initial,body.frequency,body.fee_bps,body.risk_free)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    result.update(source="Sample · Synthetic" if body.source=="sample" else "Yahoo Finance · Adjusted Close",
                  selection="Custom fixed allocation" if body.weights else f"{profile} fixed model allocation",
                  benchmarkTickers=benchmarks, weights=weights)
    if user := auth.get_user(request):
        with connection() as execute:
            result["id"] = str(uuid4())
            execute("INSERT INTO backtests(id,user_id,payload) VALUES(?,?,?)",
                    (result["id"],user["id"],json.dumps(result,allow_nan=False)))
    return result

@api.get("/backtests", tags=["backtesting"])
def saved_backtests(user: User):
    with connection() as execute:
        rows = execute("SELECT id,payload,created_at FROM backtests WHERE user_id=? ORDER BY created_at DESC LIMIT 10",
                       (user["id"],)).fetchall()
    return [dict(json.loads(row["payload"]),created_at=row["created_at"]) for row in rows]

class Watchlist(BaseModel):
    tickers: Annotated[list[Symbol],Field(max_length=300)]

@api.get("/watchlist", tags=["accounts"])
def watchlist(user: User):
    with connection() as execute:
        rows = execute("SELECT ticker FROM watchlists WHERE user_id=? ORDER BY ticker",(user["id"],)).fetchall()
    return [row["ticker"] for row in rows]

@api.put("/watchlist", tags=["accounts"])
def update_watchlist(body: Watchlist, user: User):
    tickers = sorted(set(body.tickers))
    if any(t not in engine.UNIVERSE for t in tickers):
        raise HTTPException(422,"Watchlists require tracked stock tickers.")
    with connection() as execute:
        execute("UPDATE users SET email=email WHERE id=?", (user["id"],))
        execute("DELETE FROM watchlists WHERE user_id=?", (user["id"],))
        for ticker in tickers:
            execute("INSERT INTO watchlists VALUES(?,?)", (user["id"],ticker))
    return tickers

class AlertCreate(BaseModel):
    ticker: Symbol
    direction: Literal["above","below"]
    threshold: float = Field(gt=0,le=1_000_000,allow_inf_nan=False)

@api.get("/alerts", tags=["alerts"])
def alerts(user: User):
    with connection() as execute:
        rows = execute("""SELECT id,ticker,direction,threshold,triggered_at,created_at FROM alerts
                       WHERE user_id=? ORDER BY created_at DESC LIMIT 100""",(user["id"],)).fetchall()
    return [dict(row) for row in rows]

@api.post("/alerts", status_code=201, tags=["alerts"])
def create_alert(body: AlertCreate, user: User):
    if body.ticker not in engine.UNIVERSE:
        raise HTTPException(422,"Select a tracked company.")
    with connection() as execute:
        row = execute("""INSERT INTO alerts(id,user_id,ticker,direction,threshold) VALUES(?,?,?,?,?)
                      RETURNING id,ticker,direction,threshold,triggered_at,created_at""",
                      (str(uuid4()),user["id"],body.ticker,body.direction,body.threshold)).fetchone()
    return dict(row)

@api.delete("/alerts/{alert_id}", tags=["alerts"])
def delete_alert(alert_id: str, user: User):
    with connection() as execute:
        removed = execute("DELETE FROM alerts WHERE id=? AND user_id=? RETURNING id",(alert_id,user["id"])).fetchone()
    if not removed:
        raise HTTPException(404,"Alert was not found.")
    return {"ok":True}

app.include_router(api)
