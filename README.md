# EquityLens

EquityLens combines a 300-company stock universe, factor rankings, portfolio construction, and historical simulation. The main application uses Next.js and FastAPI. The Streamlit research companion shares the Python analytics engine and can run independently in sample mode.

## Project structure

```text
app/                 Next.js routes, layout and global styles
components/          React workspace, charts and controls
backend/             FastAPI service, market ingestion and numerical engine
db/schema.sql        PostgreSQL tables, constraints and indexes
public/universe.json 300-company universe
streamlit_app.py     Streamlit research entry point
Dockerfile           FastAPI production image
compose.yaml         Local PostgreSQL, Redis and FastAPI
railway.toml         Railway build and health check configuration
```

## Local development

Run these commands from the project root in separate terminals. Use Node.js 22 or later and Python 3.12.

```sh
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/python -m uvicorn backend.main:app --port 8002
```

```sh
npm ci
npm run dev
```

Open `http://localhost:3000`. The API and interactive OpenAPI specification are at `http://127.0.0.1:8002/api/health` and `http://127.0.0.1:8002/api/docs`. The local API can use SQLite. To develop against PostgreSQL and Redis, use `docker compose up --build` in place of the direct API command. Set the environment on each process or in the hosting dashboard. Next.js uses `BACKEND_URL` for its same-origin API proxy.

```sh
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m streamlit run streamlit_app.py
```

The Streamlit companion includes rankings, ticker-level ratio evaluation, portfolio analysis and backtesting. Its standalone mode uses reproducible sample data. Set `EQUITYLENS_API_URL` to the deployed FastAPI origin to enable provider-backed rankings and the historical-price option. App accounts and saved workspace features belong to the main Next.js application.

## API surface

| Area | Routes |
| --- | --- |
| Market coverage | `GET /api/market/status`, `/indices`, `/news`, `/calendar`, `/commentary` under `/api/market` |
| Stocks | `GET /api/stocks`, `/api/stocks/{ticker}`, `/api/rankings` |
| Portfolios | `GET /api/portfolios/model/{profile}`, `POST /api/portfolios/rebalance`, authenticated `GET/POST /api/portfolios` |
| Backtests | `POST /api/backtests`, authenticated `GET /api/backtests` |
| Accounts | `POST /api/auth/register`, `/login`, `/logout`, `/forgot`, `/reset`, and `GET /api/auth/me` |
| Workspace | Authenticated `GET/PUT /api/watchlist` and `GET/POST /api/alerts` |

## Data and methodology

- The 300 unique issuers come from the SPDR S&P 500 ETF Trust holdings snapshot dated December 4, 2026. Fund weights were summed by issuer CIK and the largest listed share class represents each issuer. Company and GICS labels were joined to the S&P 500 constituents list. The universe overlaps the Nasdaq and Dow through S&P 500 membership. [State Street holdings workbook](https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx) · [S&P 500 constituent reference](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies)
- Yahoo Finance is the primary provider through yfinance. Refresh the stored universe from a separate worker. Verify provider coverage and permitted redistribution before a public launch. Sample data is generated for exploration and should never be interpreted as market observations.
- Stock scores aggregate weighted peer-percentile factors. Missing model inputs receive neutral contributions identified as estimated. Rating bands reflect model score thresholds. Screener parsing, signals and commentary are rules-based research features.
- Portfolio forecasts use assumptions about expected return, volatility and correlation. Treat growth projections as estimated scenarios. The three profiles draw from equities. The conservative profile reduces modeled equity risk through selection and concentration limits. A capital-preservation mandate would also need cash or fixed-income exposure.
- Backtests simulate fixed baskets based on adjusted close. The proxies are SPY for the S&P 500, ONEQ for the Nasdaq Composite, and DIA for the Dow Jones Industrial Average. Displayed first and last dates reflect the usable data window. Present-day constituents and preset allocations carry selection and survivorship bias. Testing a dynamic ranking strategy historically requires point-in-time membership, prices, delisting returns, as-reported fundamentals and decision-timestamp rules.

## Deployment

### FastAPI on Railway

1. Deploy this repository using the root Dockerfile. Add Railway PostgreSQL and Redis, then map the service connection strings to `DATABASE_URL` and `REDIS_URL`. The API initializes its schema on startup. Set a public HTTPS domain to reach the Vercel rewrite.
2. Set `APP_ENV=production` and `APP_ORIGIN` to the deployed frontend origin with no path. Configure the SMTP host, port, credentials and sender before enabling password recovery. The economic calendar uses the Bureau of Labor Statistics release feed. Optionally set a FRED API key for additional U.S. releases.
3. Add a separate Railway cron service using the same image and database/cache connection settings. Override the start command to `python -m backend.market`. Run after U.S. market close on weekdays, for example `30 23 * * 1-5` UTC. Use cron execution without the web service health check or restart policy. Restrict worker overlap and monitor failures, coverage and snapshot age.
4. Confirm `GET /api/health` returns HTTP 200. Run registration, login, reset delivery and alerts in the deployed environment. Verify database backup and restore and confirm trusted proxy settings before enabling forwarded-IP rate limiting.

### Next.js on Vercel

1. Import the repository, select Next.js and use the root directory. Set `BACKEND_URL` to the Railway API HTTPS origin, without `/api`.
2. Deploy. Verify the dashboard, stock details, rankings, screener, portfolio, backtest, watchlist, alerts, news, calendar and account settings. Exercise authenticated flows through the Vercel host to verify session cookies and origin validation.

### Streamlit Community Cloud

1. Connect the GitHub account and authorize Streamlit for the intended repository. For a private repository, choose the app’s intended viewer access separately.
2. Create an app from branch `main` and entry point `streamlit_app.py`. Select Python 3.12 and deploy. The root `requirements.txt` contains the companion dependencies.
3. Add `EQUITYLENS_API_URL` as a root-level secret to connect the Railway origin. The companion runs in labeled sample mode without that setting. Run a portfolio and a backtest after deployment and check the displayed data source.

## Verification commands

```sh
npm run build
.venv/bin/python -m unittest discover -s backend/tests
```

The workspace preview and live deployment depend on their respective host configuration. Verify a real market refresh, HTTPS session flow, password reset delivery, and production storage before accepting users or publishing live performance claims.
