CREATE TABLE IF NOT EXISTS dim_sector (
    sector_id SERIAL PRIMARY KEY,
    sector_name TEXT UNIQUE,
    sector_code TEXT,
    description TEXT
);

CREATE TABLE IF NOT EXISTS dim_company (
    symbol VARCHAR(20) PRIMARY KEY,
    company_name TEXT,
    sector_id INT REFERENCES dim_sector(sector_id),
    sub_sector TEXT,
    company_logo TEXT,
    website TEXT,
    nse_url TEXT,
    bse_url TEXT,
    face_value NUMERIC,
    book_value NUMERIC,
    about_company TEXT
);

CREATE TABLE IF NOT EXISTS dim_year (
    year_id SERIAL PRIMARY KEY,
    year_label VARCHAR(20) UNIQUE,
    fiscal_year INT,
    quarter VARCHAR(4),
    is_ttm BOOLEAN DEFAULT FALSE,
    is_half_year BOOLEAN DEFAULT FALSE,
    sort_order INT
);

CREATE TABLE IF NOT EXISTS dim_health_label (
    label_id SERIAL PRIMARY KEY,
    label_name VARCHAR(20) UNIQUE,
    min_score NUMERIC,
    max_score NUMERIC,
    color_hex VARCHAR(7)
);

CREATE TABLE IF NOT EXISTS fact_balance_sheet (
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    year_id INT REFERENCES dim_year(year_id),
    equity_capital NUMERIC,
    reserves NUMERIC,
    borrowings NUMERIC,
    other_liabilities NUMERIC,
    total_liabilities NUMERIC,
    fixed_assets NUMERIC,
    cwip NUMERIC,
    investments NUMERIC,
    other_asset NUMERIC,
    total_assets NUMERIC,
    debt_to_equity NUMERIC,
    PRIMARY KEY (symbol, year_id)
);

CREATE TABLE IF NOT EXISTS fact_profit_loss (
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    year_id INT REFERENCES dim_year(year_id),
    sales NUMERIC,
    expenses NUMERIC,
    operating_profit NUMERIC,
    opm_percentage NUMERIC,
    other_income NUMERIC,
    interest NUMERIC,
    depreciation NUMERIC,
    profit_before_tax NUMERIC,
    tax_percentage NUMERIC,
    net_profit NUMERIC,
    eps NUMERIC,
    dividend_payout NUMERIC,
    net_profit_margin_pct NUMERIC,
    expense_ratio_pct NUMERIC,
    interest_coverage NUMERIC,
    PRIMARY KEY (symbol, year_id)
);

CREATE TABLE IF NOT EXISTS fact_cash_flow (
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    year_id INT REFERENCES dim_year(year_id),
    operating_activity NUMERIC,
    investing_activity NUMERIC,
    financing_activity NUMERIC,
    net_cash_flow NUMERIC,
    free_cash_flow NUMERIC,
    PRIMARY KEY (symbol, year_id)
);

CREATE TABLE IF NOT EXISTS fact_analysis (
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    period_label VARCHAR(20),
    compounded_sales_growth_pct NUMERIC,
    compounded_profit_growth_pct NUMERIC,
    stock_price_cagr_pct NUMERIC,
    roe_pct NUMERIC,
    PRIMARY KEY (symbol, period_label)
);

CREATE TABLE IF NOT EXISTS fact_pros_cons (
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    is_pro BOOLEAN,
    category VARCHAR(10),
    text TEXT,
    source VARCHAR(20),
    confidence NUMERIC,
    generated_at TIMESTAMP,
    PRIMARY KEY (symbol, category, text)
);

CREATE TABLE IF NOT EXISTS fact_documents (
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    year_id INT REFERENCES dim_year(year_id),
    document_year VARCHAR(20),
    document_link TEXT,
    PRIMARY KEY (symbol, document_year)
);
