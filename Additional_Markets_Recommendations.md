# MONey Machine --- Recommended Additional Markets

## Purpose

MONey Machine already supports **Forex, Crypto, and Stocks**. Do not
rebuild or replace these markets. This document describes additional
markets that can be added gradually, using the existing system
architecture and coding style.

**Important:** First inspect the existing codebase, trading engine,
broker/exchange adapters, dashboard, Telegram bots, database, strategy
system, and risk controls. Reuse existing components wherever possible.
Do not make breaking changes to currently working markets.

## Recommended markets to add

### 1. ETFs and Funds --- First priority

Add exchange-traded funds (ETFs) and supported investment funds.

Examples: - SPY, QQQ, VOO - Sector ETFs (technology, energy, healthcare,
etc.) - Broad-market and international ETFs

Requirements: - Search/list supported symbols and show market
information. - Use the same signal, order, portfolio, history, and risk
systems already used for stocks. - Clearly identify an instrument as an
ETF/fund, not an individual stock. - Check the broker's available
instruments and trading permissions.

### 2. Commodities --- High priority

Add commodity markets where the connected provider supports them.

Examples: - Gold - Silver - Crude oil - Natural gas - Agricultural
commodities, if available

Requirements: - Display symbol, instrument type, quote, chart, and
trading hours. - Support the correct instrument format offered by the
broker (for example, spot, CFD, or futures). Do not assume all forms are
available. - Use provider-specific symbol mapping. - Include contract
specifications, fees, and risk information when applicable.

### 3. Futures --- Advanced

Add futures only after the platform can safely handle contract-based
instruments.

Examples: - Equity index futures - Gold futures - Crude oil futures -
Currency futures

Requirements: - Store contract details such as expiry date, contract
size, tick size/value, and margin when supplied by the provider. -
Handle contract expiry and rollover carefully. Never roll a position
automatically without explicit settings and safeguards. - Distinguish
each contract from its underlying market. - Verify order types, trading
hours, margin, and permissions with the provider.

### 4. Market Indices --- Market data first

Add major indices for market monitoring and analysis.

Examples: - S&P 500 - NASDAQ-100 - Dow Jones Industrial Average - FTSE
100 - DAX - Nikkei 225

Requirements: - Start with displaying index quotes, charts, indicators,
and alerts. - An index itself is generally not directly tradable. If
trading is desired, use a supported instrument linked to it (such as an
ETF, futures contract, or other broker product) and label that
instrument clearly. - Do not send orders for a non-tradable index
symbol.

### 5. Options --- Later / advanced

Add options only when the system has the required data and
risk-management capabilities.

Requirements: - Represent option contracts accurately: underlying,
expiry, strike, call/put, and contract multiplier. - Display the option
chain and available quotes, if supported. - Validate buying power,
contract quantity, expiry, and order rules. - Provide risk information.
Options strategies can have complex or substantial losses. - Begin with
market data and paper trading; enable live trading only after testing
and provider permission.

### 6. Bonds and Treasury products --- Later

Add supported government or corporate bond products, or bond-related
ETFs if direct bonds are not available.

Requirements: - Identify the product type clearly (bond, Treasury, or
bond ETF). - Display provider-supported price, yield, maturity, and
other available details. - Do not treat yield as the same thing as price
or profit. - Use the broker's product rules, quotes, and trading
permissions.

### 7. Additional metals and industrial commodities --- Optional expansion

Examples: - Copper - Platinum - Palladium - Aluminium, if supported

These can be added through the commodities integration, rather than
creating a separate trading engine for every commodity.

## Implementation approach

### Keep one shared trading core

Use the existing common services wherever possible:

-   Market data and symbol search
-   Charts and historical candles
-   Strategy signals
-   Order management
-   Portfolio and position tracking
-   Risk management
-   Trade history and reporting
-   Notifications and Telegram bots
-   Backtesting and paper trading
-   Dashboard components

Add a separate **market/provider adapter** only where product rules or
API differences require it. Avoid duplicating the entire trading engine.

### Suggested rollout

1.  **ETFs and funds** --- reuse stock infrastructure.
2.  **Commodities** --- begin with supported, simple instruments and
    market data.
3.  **Indices** --- add market monitoring and alerts; only trade linked
    products.
4.  **Futures** --- implement contract metadata, expiry, margin, and
    rollover safeguards.
5.  **Bonds/Treasury products** --- add supported instruments and their
    unique data fields.
6.  **Options** --- last, after option-chain data and advanced risk
    checks are available.
7.  **Additional metals** --- expand the commodities catalog as provider
    support allows.

## Safety and reliability requirements

-   Keep **Paper Trading** available for every new market before live
    trading.
-   Live trading must be disabled by default for a newly added market.
-   Reuse central risk controls: maximum position size, exposure limits,
    daily loss limit, drawdown limit, and emergency stop.
-   Never assume an API/provider supports a symbol or product. Check
    provider capabilities and permissions.
-   Store API credentials securely. Never print secrets in logs,
    dashboard messages, or Telegram.
-   Validate symbols, prices, quantities, order types, contract details,
    and trading status before submitting orders.
-   Handle API failures, rate limits, stale market data, duplicate
    orders, partial fills, and disconnected accounts safely.
-   Record decisions, signals, orders, fills, errors, and user actions
    in the existing audit/history system.
-   Use clear labels to distinguish live, paper, data-only, and
    unavailable instruments.
-   Do not promise profits or allow a market to go live until tests and
    safeguards pass.

## Agent task checklist

Before coding: - \[ \] Inspect the current project and document the
existing architecture. - \[ \] Confirm which markets, data providers,
and broker adapters are already supported. - \[ \] Identify reusable
stock/Forex/Crypto components and current risk controls. - \[ \] Propose
a small implementation plan without changing working markets.

For each market added: - \[ \] Confirm provider support and
permissions. - \[ \] Add instrument types and symbol mapping. - \[ \]
Add market data, charting, and watchlist support. - \[ \] Connect to
existing strategies only where instrument rules are compatible. - \[ \]
Add order handling only for instruments the provider confirms are
tradable. - \[ \] Add market-specific validation and risk checks. - \[
\] Add dashboard and Telegram status/alerts. - \[ \] Add tests,
paper-trading checks, error handling, and documentation. - \[ \] Keep
live trading disabled until the user explicitly enables it after
testing.

## Final instruction to the coding agent

Implement these additions **incrementally**, following the project's
existing language, framework, folder structure, database conventions,
and deployment setup. Do not rewrite the application, migrate
frameworks, or break currently working Forex, Crypto, or Stock features.
Start by auditing the code and reporting which recommendations are
already present, missing, or unsupported by the current broker/provider.
Then implement the highest-priority missing market (ETFs/Funds) and
proceed one phase at a time, with tests and a clear summary of files
changed.
