import os
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

PG_USER = os.getenv('PGUSER', 'postgres')
PG_PASSWORD = os.getenv('PGPASSWORD', 'Harsha@1315')
PG_HOST = os.getenv('PGHOST', 'localhost')
PG_PORT = os.getenv('PGPORT', '5432')
PG_DATABASE = os.getenv('PGDATABASE', 'b100_intelligence')
MAINTENANCE_DB = os.getenv('PGMAINTENANCE_DB', 'postgres')


def build_url(database: str) -> str:
    from urllib.parse import quote_plus

    password = quote_plus(PG_PASSWORD)
    return f'postgresql+psycopg2://{PG_USER}:{password}@{PG_HOST}:{PG_PORT}/{database}'


def ensure_database_exists() -> None:
    root_engine = create_engine(build_url(MAINTENANCE_DB))
    with root_engine.connect().execution_options(isolation_level='AUTOCOMMIT') as conn:
        exists = conn.execute(
            text('SELECT 1 FROM pg_database WHERE datname = :name'),
            {'name': PG_DATABASE},
        ).scalar()
        if not exists:
            print(f"Database '{PG_DATABASE}' does not exist, creating it...")
            conn.execute(text(f'CREATE DATABASE "{PG_DATABASE}"'))
        else:
            print(f"Database '{PG_DATABASE}' already exists.")
    root_engine.dispose()


def get_engine():
    return create_engine(build_url(PG_DATABASE), future=True)


def create_schema(engine):
    schema_sql = """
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
"""
    with engine.begin() as conn:
        conn.execute(text(schema_sql))


def upsert_dataframe(conn, table, df, conflict_keys):
    if df.empty:
        return

    columns = df.columns.tolist()
    insert_columns = ", ".join(columns)
    bind_columns = ", ".join(f":{col}" for col in columns)
    update_columns = [col for col in columns if col not in conflict_keys]
    if update_columns:
        updates = ", ".join(f"{col}=EXCLUDED.{col}" for col in update_columns)
    else:
        updates = ""

    conflict_clause = (
        f"ON CONFLICT ({', '.join(conflict_keys)}) DO UPDATE SET {updates}"
        if updates
        else f"ON CONFLICT ({', '.join(conflict_keys)}) DO NOTHING"
    )

    stmt = text(
        f"INSERT INTO {table} ({insert_columns}) VALUES ({bind_columns}) {conflict_clause}"
    )
    records = []
    for _, row in df.iterrows():
        clean_row = {}
        for key, value in row.items():
            if pd.isna(value):
                clean_row[key] = None
            elif isinstance(value, np.generic):
                clean_row[key] = value.item()
            else:
                clean_row[key] = value
        records.append(clean_row)
    conn.execute(stmt, records)


def load_dim_sector(conn):
    path = Path('data/sector_mapping.csv')
    sector_df = pd.read_csv(
        path,
        dtype={"symbol": str, "sector_id": int, "sector_name": str, "sector_code": str, "description": str},
    )
    sector_df = sector_df.fillna("")
    sector_df = sector_df[['sector_id', 'sector_name', 'sector_code', 'description']]
    sector_df = sector_df.drop_duplicates(subset=['sector_id', 'sector_name'])
    upsert_dataframe(conn, 'dim_sector', sector_df, ['sector_id'])
    print(f'Loaded {len(sector_df)} dim_sector rows')


def build_year_dim_rows(year_labels):
    labels = set([str(label).strip() for label in year_labels if pd.notna(label)])
    rows = []
    for label in sorted(labels):
        if label == 'TTM':
            fiscal_year = None
            quarter = None
            is_ttm = True
            is_half_year = False
            sort_order = 9999
        else:
            parts = label.split(' ')
            if len(parts) == 2 and parts[0] in {'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'}:
                month, year = parts
                fiscal_year = int(year)
                quarter = {
                    'Jan': 'Q3',
                    'Feb': 'Q3',
                    'Mar': 'Q4',
                    'Apr': 'Q1',
                    'May': 'Q1',
                    'Jun': 'Q1',
                    'Jul': 'Q2',
                    'Aug': 'Q2',
                    'Sep': 'Q2',
                    'Oct': 'Q3',
                    'Nov': 'Q3',
                    'Dec': 'Q3',
                }[month]
                is_ttm = False
                is_half_year = month in {'Jun', 'Sep'}
                sort_order = fiscal_year * 10 + {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}[quarter]
            else:
                fiscal_year = int(label) if label.isdigit() else None
                quarter = None
                is_ttm = False
                is_half_year = False
                sort_order = int(label) if label.isdigit() else None
        rows.append({
            'year_label': label,
            'fiscal_year': fiscal_year,
            'quarter': quarter,
            'is_ttm': is_ttm,
            'is_half_year': is_half_year,
            'sort_order': sort_order,
        })
    return pd.DataFrame(rows)


def load_dim_year(conn, year_labels):
    year_df = build_year_dim_rows(year_labels)
    upsert_dataframe(conn, 'dim_year', year_df, ['year_label'])
    print(f'Loaded {len(year_df)} dim_year rows')


def load_dim_company(conn):
    companies = pd.read_csv(Path('data/clean/companies.csv'), dtype=str)
    companies = companies.rename(columns={
        'id': 'symbol',
        'nse_profile': 'nse_url',
        'bse_profile': 'bse_url',
    })
    companies['company_name'] = companies['company_name'].astype(str).str.strip()
    companies['about_company'] = companies['about_company'].astype(str).str.strip()
    if 'sector' not in companies.columns:
        companies['sector'] = None

    if 'sector_id' not in companies.columns:
        sector_map = pd.read_csv(Path('data/sector_mapping.csv'), dtype=str).rename(columns={'sector_name': 'sector'})
        companies = companies.merge(sector_map[['sector', 'sector_id']], how='left', on='sector')
    companies['sector_id'] = companies['sector_id'].astype(pd.Int64Dtype())

    fact_symbol_sources = [
        Path('data/clean/balancesheet.csv'),
        Path('data/clean/profitandloss.csv'),
        Path('data/clean/cashflow.csv'),
        Path('data/clean/documents.csv'),
    ]
    fact_symbols = set()
    for path in fact_symbol_sources:
        df = pd.read_csv(path, dtype=str)
        if 'symbol' in df.columns:
            fact_symbols.update(df['symbol'].dropna().astype(str).tolist())
        if 'company_id' in df.columns:
            fact_symbols.update(df['company_id'].dropna().astype(str).tolist())
    missing_symbols = sorted(fact_symbols - set(companies['symbol'].astype(str).dropna().tolist()))
    if missing_symbols:
        placeholders = pd.DataFrame([
            {
                'symbol': symbol,
                'company_name': symbol,
                'sector_id': pd.NA,
                'sub_sector': None,
                'company_logo': None,
                'website': None,
                'nse_url': None,
                'bse_url': None,
                'face_value': None,
                'book_value': None,
                'about_company': None,
            }
            for symbol in missing_symbols
        ])
        companies = pd.concat([companies, placeholders], ignore_index=True)
        print(f'Added {len(placeholders)} placeholder dim_company rows for missing symbols: {missing_symbols}')

    output_columns = [
        'symbol',
        'company_name',
        'sector_id',
        'sub_sector',
        'company_logo',
        'website',
        'nse_url',
        'bse_url',
        'face_value',
        'book_value',
        'about_company',
    ]
    companies = companies.reindex(columns=output_columns)
    upsert_dataframe(conn, 'dim_company', companies, ['symbol'])
    print(f'Loaded {len(companies)} dim_company rows')


def load_fact_table(conn, table_name, path, unique_keys, rename_columns=None, allowed_columns=None):
    df = pd.read_csv(path)
    if rename_columns:
        df = df.rename(columns=rename_columns)
    if 'year_label' in df.columns:
        year_dim = pd.read_sql(text('SELECT year_id, year_label FROM dim_year'), conn)
        df = df.merge(year_dim, on='year_label', how='left')
    if allowed_columns is not None:
        df = df[[col for col in allowed_columns if col in df.columns]]
    before_rows = len(df)
    df = df.dropna(subset=unique_keys)
    after_rows = len(df)
    if before_rows != after_rows:
        print(f'Dropped {before_rows - after_rows} rows from {table_name} because of null unique key values')
    upsert_dataframe(conn, table_name, df, unique_keys)
    print(f'Loaded {len(df)} rows into {table_name}')


def load_facts(conn):
    load_fact_table(
        conn,
        'fact_balance_sheet',
        Path('data/clean/balancesheet.csv'),
        ['symbol', 'year_id'],
        {'company_id': 'symbol'},
        [
            'symbol',
            'year_id',
            'equity_capital',
            'reserves',
            'borrowings',
            'other_liabilities',
            'total_liabilities',
            'fixed_assets',
            'cwip',
            'investments',
            'other_asset',
            'total_assets',
            'debt_to_equity',
        ],
    )
    load_fact_table(
        conn,
        'fact_profit_loss',
        Path('data/clean/profitandloss.csv'),
        ['symbol', 'year_id'],
        {'company_id': 'symbol'},
        [
            'symbol',
            'year_id',
            'sales',
            'expenses',
            'operating_profit',
            'opm_percentage',
            'other_income',
            'interest',
            'depreciation',
            'profit_before_tax',
            'tax_percentage',
            'net_profit',
            'eps',
            'dividend_payout',
            'net_profit_margin_pct',
            'expense_ratio_pct',
            'interest_coverage',
        ],
    )
    load_fact_table(
        conn,
        'fact_cash_flow',
        Path('data/clean/cashflow.csv'),
        ['symbol', 'year_id'],
        {'company_id': 'symbol'},
        [
            'symbol',
            'year_id',
            'operating_activity',
            'investing_activity',
            'financing_activity',
            'net_cash_flow',
            'free_cash_flow',
        ],
    )
    load_fact_table(
        conn,
        'fact_analysis',
        Path('data/clean/analysis.csv'),
        ['symbol', 'period_label'],
        {'company_id': 'symbol'},
        [
            'symbol',
            'period_label',
            'compounded_sales_growth_pct',
            'compounded_profit_growth_pct',
            'stock_price_cagr_pct',
            'roe_pct',
        ],
    )
    load_fact_table(
        conn,
        'fact_pros_cons',
        Path('data/clean/prosandcons.csv'),
        ['symbol', 'category', 'text'],
        {'company_id': 'symbol'},
        [
            'symbol',
            'is_pro',
            'category',
            'text',
            'source',
            'confidence',
            'generated_at',
        ],
    )
    load_fact_table(
        conn,
        'fact_documents',
        Path('data/clean/documents.csv'),
        ['symbol', 'document_year'],
        {'company_id': 'symbol'},
        [
            'symbol',
            'year_id',
            'document_year',
            'document_link',
        ],
    )


def load_health_labels(conn):
    labels = [
        {'label_id': 1, 'label_name': 'EXCELLENT', 'min_score': 90, 'max_score': 100, 'color_hex': '#006400'},
        {'label_id': 2, 'label_name': 'GOOD', 'min_score': 75, 'max_score': 89.99, 'color_hex': '#228B22'},
        {'label_id': 3, 'label_name': 'AVERAGE', 'min_score': 60, 'max_score': 74.99, 'color_hex': '#FFD700'},
        {'label_id': 4, 'label_name': 'WEAK', 'min_score': 45, 'max_score': 59.99, 'color_hex': '#FF8C00'},
        {'label_id': 5, 'label_name': 'POOR', 'min_score': 0, 'max_score': 44.99, 'color_hex': '#DC143C'},
    ]
    upsert_dataframe(conn, 'dim_health_label', pd.DataFrame(labels), ['label_id'])
    print('Loaded dim_health_label rows')


def run_quality_checks(conn):
    checks = [
        ('dim_company', 'SELECT COUNT(*) FROM dim_company'),
        ('dim_sector', 'SELECT COUNT(*) FROM dim_sector'),
        ('dim_year', 'SELECT COUNT(*) FROM dim_year'),
        ('fact_balance_sheet', 'SELECT COUNT(*) FROM fact_balance_sheet'),
        ('fact_profit_loss', 'SELECT COUNT(*) FROM fact_profit_loss'),
        ('fact_cash_flow', 'SELECT COUNT(*) FROM fact_cash_flow'),
        ('fact_analysis', 'SELECT COUNT(*) FROM fact_analysis'),
        ('fact_pros_cons', 'SELECT COUNT(*) FROM fact_pros_cons'),
        ('fact_documents', 'SELECT COUNT(*) FROM fact_documents'),
    ]
    for name, sql in checks:
        result = conn.execute(text(sql)).scalar()
        print(f'{name}: {result} rows')

    missing_sector = conn.execute(text('SELECT COUNT(*) FROM dim_company WHERE sector_id IS NULL')).scalar()
    print(f'Companies without sector_id: {missing_sector}')


def main():
    ensure_database_exists()
    engine = get_engine()
    create_schema(engine)
    with engine.begin() as conn:
        load_dim_sector(conn)
        load_dim_company(conn)
        year_labels = pd.concat([
            pd.read_csv(Path('data/clean/balancesheet.csv'))['year_label'],
            pd.read_csv(Path('data/clean/profitandloss.csv'))['year_label'],
            pd.read_csv(Path('data/clean/cashflow.csv'))['year_label'],
            pd.read_csv(Path('data/clean/documents.csv'))['document_year'].astype(str),
        ], ignore_index=True)
        load_dim_year(conn, year_labels)
        load_health_labels(conn)
        load_facts(conn)
        run_quality_checks(conn)
    print('Warehouse load completed.')


if __name__ == '__main__':
    main()
