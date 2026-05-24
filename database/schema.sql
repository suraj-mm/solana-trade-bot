CREATE TABLE IF NOT EXISTS sol_ohlcv (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    open DOUBLE PRECISION NOT NULL,
    high DOUBLE PRECISION NOT NULL,
    low DOUBLE PRECISION NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    volume DOUBLE PRECISION NOT NULL,
    trade_count INTEGER NOT NULL,
    quote_asset_volume DOUBLE PRECISION NOT NULL,
    taker_buy_base DOUBLE PRECISION NOT NULL,
    taker_buy_quote DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE TABLE IF NOT EXISTS sol_features (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    vwap DOUBLE PRECISION NOT NULL,
    atr_14 DOUBLE PRECISION NOT NULL,
    rvol DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);
