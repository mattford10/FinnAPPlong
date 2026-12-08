"""Research companion for Streamlit Community Cloud."""
import csv
import json
import os
from datetime import date
from html import escape
from io import StringIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import plotly.express as px
import streamlit as st

from backend.engine import BENCHMARKS, PROFILES, UNIVERSE, backtest, model_portfolio, sample_history, sample_stocks
from backend.ratios import format_ratio, ratio_analysis

st.set_page_config(page_title="EquityLens Research", page_icon="📈", layout="wide")
st.title("EquityLens Research")
st.caption("Stock rankings, portfolio construction, and historical simulation")
api = os.getenv("EQUITYLENS_API_URL", "").rstrip("/")

def request(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    query = Request(f"{api}/api/{path}", data=data, headers={"Content-Type": "application/json"})
    try:
        with urlopen(query, timeout=45 if data else 8) as response:
            return json.load(response)
    except HTTPError as error:
        try:
            detail = json.load(error).get("detail")
        except (ValueError, AttributeError):
            detail = None
        raise ValueError(detail if isinstance(detail, str) else f"Data service returned HTTP {error.code}.") from error
    except (URLError, TimeoutError) as error:
        raise ValueError("The data service is unavailable.") from error

@st.cache_data(ttl=120, max_entries=2)
def live_snapshot(api_url):
    return request("stocks")

try:
    stocks = live_snapshot(api) if api else sample_stocks()
except ValueError as exc:
    st.warning(f"{exc} Showing sample data.")
    stocks = sample_stocks()
live_count = sum(s["source"] != "Sample" for s in stocks)
if live_count:
    st.info(f"{live_count} of {len(stocks)} companies use provider data. Check each row’s source and market date. Portfolio projections are estimated.")
else:
    st.info("Sample mode · Prices, model scores, and simulated history are illustrative. Portfolio projections are estimated.")
profiles = list(PROFILES)
index_names = list(BENCHMARKS)
areas = st.tabs(["Rankings", "Portfolio Lab", "Backtesting"])

with areas[0]:
    stock_by_ticker = {stock["ticker"]: stock for stock in stocks}
    ticker = st.selectbox("Ticker to evaluate", list(stock_by_ticker), index=None, key="ticker",
                          placeholder="Search or choose a ticker", bind="query-params")
    if ticker:
        stock = stock_by_ticker[ticker]
        evaluation = ratio_analysis(stock, stocks)
        st.subheader(f"{ticker} · Financial ratio evaluation")
        source = "Sample · Estimated" if stock["source"] == "Sample" else stock["source"]
        metadata = [stock["name"], evaluation["sector"], source]
        if evaluation["asOf"]:
            metadata.append(f"Fundamentals retrieved {evaluation['asOf'][:10]}")
        if evaluation["stale"]:
            metadata.append("Stale fundamentals")
        st.caption(" · ".join(metadata))
        st.dataframe([
            {"Group": row["group"], "Ratio": row["name"], "Value": format_ratio(row["value"], row["unit"]),
             "Sector median": (f"{format_ratio(row['median'], row['unit'])} ({row['peerCount']} peers)"
                               if row["median"] is not None else "Unavailable"),
             "Comparison": row["comparison"], "Source": row["source"], "Interpretation": row["note"]}
            for row in evaluation["ratios"]
        ], hide_index=True, width="stretch")
        st.caption("Medians use at least five other tracked companies in the same sector with usable values from the same source.")

    st.subheader("Stock rankings")
    sector_set = sorted({s["sector"] for s in stocks})
    left, middle, right = st.columns(3)
    query = left.text_input("Company or ticker").casefold().strip()
    sector = middle.selectbox("Sector", ["All sectors", *sector_set])
    threshold = right.slider("Minimum score", 0, 100, 0)
    shortlist = [s for s in stocks if (sector == "All sectors" or s["sector"] == sector)
                 and s["score"] >= threshold and query in f'{s["ticker"]} {s["name"]}'.casefold()]
    columns = {"rank": "Rank", "ticker": "Ticker", "name": "Company", "sector": "Sector", "price": "Price",
               "change": "Change", "score": "Score", "rating": "Rating", "source": "Source"}
    if live_count:
        columns["asOf"] = "Price date"
    sort_control, direction_control, export_control = st.columns([2, 1, 2], vertical_alignment="bottom")
    sort_key = sort_control.selectbox("Sort by", list(columns), format_func=columns.__getitem__)
    descending = direction_control.checkbox("Descending")
    shortlist = sorted((stock for stock in shortlist if stock.get(sort_key) is not None),
                       key=lambda stock: stock[sort_key], reverse=descending) + [
                           stock for stock in shortlist if stock.get(sort_key) is None
                       ]
    export = StringIO()
    writer = csv.writer(export)
    writer.writerow(columns.values())
    writer.writerows([stock.get(key) for key in columns] for stock in shortlist)
    export_control.download_button("Download CSV", export.getvalue(), "equitylens-rankings.csv", "text/csv",
                                   on_click="ignore")
    st.caption(f"{len(shortlist)} of {len(stocks)} companies. Ticker links open ratios in a new tab.")

    app_url = st.context.url or ""
    rows_html = []
    for stock in shortlist:
        ticker_label = escape(stock["ticker"])
        ticker_link = escape(f"{app_url}?{urlencode({'ticker': stock['ticker']})}", quote=True)
        values = {
            "ticker": f'<a href="{ticker_link}" target="_blank" rel="noopener noreferrer" '
                      f'aria-label="{ticker_label} ratios (opens in a new tab)">{ticker_label} ↗</a>',
            "price": f"${stock['price']:,.2f}",
            "change": f"{stock['change']:+.2f}%",
        }
        cells = [values[key] if key in values else escape(str(stock[key])) if stock.get(key) is not None else "—"
                 for key in columns]
        rows_html.append("<tr>" + "".join(f"<td>{value}</td>" for value in cells) + "</tr>")
    if rows_html:
        headings = "".join(f'<th scope="col">{label}</th>' for label in columns.values())
        st.html(f"""
            <style>
              .ticker-rankings {{ max-height: 26rem; overflow: auto; border: 1px solid #dfe3ee; border-radius: .5rem; }}
              .ticker-rankings table {{ width: 100%; border-collapse: separate; border-spacing: 0; margin: 0; }}
              .ticker-rankings th, .ticker-rankings td {{ white-space: nowrap; padding: .55rem .7rem; }}
              .ticker-rankings th {{ position: sticky; top: 0; background: #eef0f8; color: #192344; z-index: 1; text-align: left; }}
              .ticker-rankings a {{ display: inline-block; padding: .25rem .35rem; font-weight: 650; }}
              .ticker-rankings a:focus-visible {{ outline: 2px solid currentColor; outline-offset: 2px; }}
            </style>
            <div class="ticker-rankings" role="region" aria-label="Stock rankings table" tabindex="0">
              <table aria-label="Stock rankings"><thead><tr>{headings}</tr></thead>
              <tbody>{"".join(rows_html)}</tbody></table>
            </div>
        """)
    else:
        st.info("No companies match your filters.")

with areas[1]:
    st.subheader("Portfolio lab")
    profile = st.radio("Risk profile", profiles, index=1, horizontal=True)
    try:
        model = request(f"portfolios/model/{profile}") if live_count else model_portfolio(profile, stocks, date.today())
    except ValueError as exc:
        st.warning(f"{exc} Showing sample allocation.")
        model = model_portfolio(profile, sample_stocks(), date.today())
    st.caption(model["source"])
    a, b, c = st.columns(3)
    a.metric("Expected annual return · Estimated", f'{model["expected"]:.2f}%')
    b.metric("Risk score · Estimated", f'{model["risk"]}/100')
    c.metric("Annualized volatility · Estimated", f'{model["volatility"]:.2f}%')
    chart_col, pie_col = st.columns([3, 2])
    chart_col.plotly_chart(px.line(model["growth"], x="date", y="Portfolio", title="Estimated growth on $10,000",
                                   labels={"date": "Year", "Portfolio": "Value (USD)"}), width="stretch")
    pie_col.plotly_chart(px.pie(names=list(model["sectors"]), values=list(model["sectors"].values()),
                               hole=.58, title="Sector allocation"), width="stretch")
    st.dataframe(model["allocation"], hide_index=True, width="stretch")
    with st.expander("Estimated risk vs. return"):
        st.plotly_chart(px.scatter(model["allocation"], x="volatility", y="expected", color="sector",
                                    hover_name="ticker", size="weight",
                                    labels={"volatility":"Annual volatility (%)","expected":"Annual return (%)"}),
                        width="stretch")
    with st.expander("Estimated correlation matrix"):
        labels = [s["ticker"] for s in model["allocation"]]
        st.plotly_chart(px.imshow(model["correlation"], x=labels, y=labels, zmin=-1, zmax=1,
                                  color_continuous_scale="RdBu", origin="upper"), width="stretch")

@st.cache_data(ttl=3600, max_entries=50)
def simulate(start, end, weights, benchmarks, initial, frequency, fee, rate):
    chosen = {name: BENCHMARKS[name] for name in benchmarks}
    histories = {ticker: sample_history(ticker, start, end)
                 for ticker in (*weights, *chosen.values())}
    return backtest(histories, weights, chosen, initial, frequency, fee, rate)

with areas[2]:
    st.subheader("Historical simulation")
    st.caption("Fixed-weight research simulation. Benchmark names identify comparison proxies. Sample runs use synthetic adjusted-close paths.")
    model_name = st.selectbox("Allocation", [*profiles, "Custom"])
    tickers = st.multiselect("Custom tickers", list(UNIVERSE), default=["AAPL", "MSFT", "JPM"],
                             max_selections=15) if model_name == "Custom" else []
    with st.form("backtest"):
        first, last, capital = st.columns(3)
        start = first.date_input("Start", date(2021, 1, 1), min_value=date(2000, 1, 1))
        end = last.date_input("End", date(2025, 12, 31), max_value=date.today())
        initial = capital.number_input("Initial capital (USD)", min_value=100, value=10000)
        custom_weights = {}
        if tickers:
            st.caption("Weights are normalized to 100% when you run the backtest.")
            weight_columns = st.columns(min(len(tickers), 4))
            for i, ticker in enumerate(tickers):
                custom_weights[ticker] = weight_columns[i % len(weight_columns)].number_input(
                    f"{ticker} weight", min_value=.01, max_value=100.0, value=round(100/len(tickers), 2),
                    key=f"weight:{ticker}")
        benchmarks = st.multiselect("Benchmarks", index_names, default=index_names)
        source = st.selectbox("Price history", ["Sample", "Yahoo Finance"] if api else ["Sample"])
        a, b, c = st.columns(3)
        frequency = a.selectbox("Rebalance", ["monthly", "quarterly", "none"])
        fee = b.number_input("Transaction fee (bps)", min_value=0, max_value=250, value=5)
        rate = c.number_input("Risk-free rate (%)", min_value=0.0, max_value=20.0, value=2.0)
        run = st.form_submit_button("Run backtest", type="primary")
    if run:
        try:
            if start >= end:
                raise ValueError("Choose an end date after the start date.")
            if (end - start).days > 366 * 20:
                raise ValueError("The maximum backtest range is 20 years.")
            if model_name == "Custom":
                if not tickers:
                    raise ValueError("Choose at least one ticker.")
                weights = {ticker: value / sum(custom_weights.values()) for ticker, value in custom_weights.items()}
            else:
                from backend.engine import preset_weights
                weights = preset_weights(model_name)
            if source == "Yahoo Finance":
                st.session_state["result"] = request("backtests", {
                    "start": start.isoformat(), "end": end.isoformat(),
                    **({"weights": weights} if model_name == "Custom" else {"profile": model_name}),
                    "benchmarks": benchmarks, "initial": initial, "frequency": frequency,
                    "fee_bps": fee, "risk_free": rate/100, "source": "yahoo",
                })
            else:
                st.session_state["result"] = simulate(start, end, weights, benchmarks, initial, frequency, fee, rate/100)
            st.session_state["source"] = source
        except ValueError as exc:
            st.session_state.pop("result", None)
            st.error(str(exc))
    if result := st.session_state.get("result"):
        st.caption(f'{result["observations"]:,} observations · {result["start"]} to {result["end"]} · {st.session_state["source"]}')
        st.plotly_chart(px.line(result["curve"], x="date", y=list(result["stats"]),
                                labels={"value": "Value (USD)", "date": "Date", "variable": "Series"}), width="stretch")
        metric_names = {"cagr":"CAGR (%)","total":"Total return (%)","drawdown":"Max drawdown (%)",
                        "sharpe":"Sharpe","volatility":"Volatility (%)"}
        stats = [{"Series": name, **{metric_names.get(k,k): round(v, 2) if v is not None else None for k,v in values.items()}}
                 for name, values in result["stats"].items()]
        st.dataframe(stats, hide_index=True, width="stretch")
        st.subheader("Annual returns (%)")
        st.dataframe([{"Year": year, **values} for year, values in result["annual"].items()],
                     hide_index=True, width="stretch")
