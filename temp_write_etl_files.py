from pathlib import Path

scripts = {
    'etl/01_extract_from_mysql.py': """import csv
import re
from pathlib import Path

import pandas as pd

RAW_SQL_PATH = Path('data/raw/scriptticker.sql')
RAW_DIR = Path('data/raw')
EXCEL_DIR = Path('data')
TABLE_SOURCES = {
    'companies': 'companies.xlsx',
    'balancesheet': 'balancesheet.xlsx',
    'profitandloss': 'profitandloss.xlsx',
    'cashflow': 'cashflow.xlsx',
    'analysis': 'analysis.xlsx',
    'prosandcons': 'prosandcons.xlsx',
    'documents': 'documents.xlsx',
}

INSERT_PATTERN = re.compile(
    r'INSERT INTO\s+[`"]?(?P<table>\w+)[`"]?\s*(?:\((?P<columns>[^)]+)\))?\s*VALUES\s*(?P<values>.*?);',
    re.IGNORECASE | re.DOTALL,
)


def split_sql_rows(values_block: str) -> list[str]:
    rows = []
    current = []
    depth = 0
    in_quote = False
    escape = False

    for ch in values_block:
        if escape:
            current.append(ch)
            escape = False
            continue

        if ch == '\\\\':
            escape = True
            current.append(ch)
            continue

        if ch == "'":
            in_quote = not in_quote
            current.append(ch)
            continue

        if ch == "(" and not in_quote:
            depth += 1
            current.append(ch)
            continue

        if ch == ")" and not in_quote:
            current.append(ch)
            depth -= 1
            if depth == 0:
                rows.append(''.join(current).strip())
                current = []
            continue

        if depth > 0:
            current.append(ch)

    return rows


def parse_sql_value(value: str):
    if value is None:
        return None

    normalized = value.strip()
    if normalized.upper() in {'NULL', 'NONE'}:
        return None

    if normalized.startswith("'") and normalized.endswith("'"):
        inner = normalized[1:-1]
        return inner.replace("''", "'")

    if normalized == "":
        return None

    if re.fullmatch(r"-?\d+", normalized):
        return int(normalized)

    if re.fullmatch(r"-?\d+\.\d+", normalized):
        return float(normalized)

    return normalized


def parse_insert_statement(statement: str):
    match = INSERT_PATTERN.search(statement)
    if not match:
        raise ValueError('Cannot parse INSERT statement')

    table = match.group('table').strip().lower()
    columns_text = match.group('columns')
    values_text = match.group('values')

    columns = [c.strip().strip('`"') for c in columns_text.split(',')] if columns_text else []

    rows = []
    for row_text in split_sql_rows(values_text):
        content = row_text.strip()[1:-1]
        values = []
        current = []
        in_quote = False
        escape = False
        for ch in content:
            if escape:
                current.append(ch)
                escape = False
                continue
            if ch == '\\\\':
                escape = True
                continue
            if ch == "'":
                in_quote = not in_quote
                current.append(ch)
                continue
            if ch == "," and not in_quote:
                values.append(''.join(current).strip())
                current = []
                continue
            current.append(ch)
        values.append(''.join(current).strip())

        row = {
            columns[i] if columns else str(i): parse_sql_value(values[i])
            for i in range(len(values))
        }
        rows.append(row)

    return table, columns, rows


def extract_from_sql():
    if not RAW_SQL_PATH.exists() or RAW_SQL_PATH.stat().st_size == 0:
        print('No SQL dump found or file is empty. Skipping SQL extraction.')
        return False

    sql_text = RAW_SQL_PATH.read_text(encoding='utf-8')
    inserts = INSERT_PATTERN.finditer(sql_text)
    any_found = False

    for insert in inserts:
        table = insert.group('table').strip().lower()
        if table not in TABLE_SOURCES:
            continue

        statement = insert.group(0)
        _, columns, rows = parse_insert_statement(statement)
        if not rows:
            continue

        any_found = True
        csv_path = RAW_DIR / f'{table}.csv'
        RAW_DIR.mkdir(parents=True, exist_ok=True)

        if not columns:
            columns = sorted(rows[0].keys())

        with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

        print(f'Extracted {len(rows)} rows for {table} into {csv_path}')

    if not any_found:
        print('No INSERT statements were found in the SQL dump.')
    return any_found


def extract_from_excel():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for table, source_file in TABLE_SOURCES.items():
        excel_path = EXCEL_DIR / source_file
        if not excel_path.exists():
            print(f'Missing Excel source: {excel_path}')
            continue

        df = pd.read_excel(excel_path, header=1)
        csv_path = RAW_DIR / f'{table}.csv'
        df.to_csv(csv_path, index=False, encoding='utf-8')
        print(f'Extracted {len(df)} rows from {excel_path.name} to {csv_path}')


def main():
    print('Starting extraction...')
    extracted_via_sql = extract_from_sql()
    if not extracted_via_sql:
        print('Falling back to Excel source files.')
        extract_from_excel()
    print('Extraction completed.')


if __name__ == '__main__':
    main()
""",
    'etl/02_clean_and_transform.py': """import re
from pathlib import Path

import numpy as np
import pandas as pd

RAW_DIR = Path('data/raw')
CLEAN_DIR = Path('data/clean')
SECTOR_MAP_PATH = Path('data/sector_mapping.csv')

CLEAN_DIR.mkdir(parents=True, exist_ok=True)

YEAR_MONTHS = {
    'JAN': 'Jan',
    'FEB': 'Feb',
    'MAR': 'Mar',
    'APR': 'Apr',
    'MAY': 'May',
    'JUN': 'Jun',
    'JUL': 'Jul',
    'AUG': 'Aug',
    'SEP': 'Sep',
    'OCT': 'Oct',
    'NOV': 'Nov',
    'DEC': 'Dec',
}

QUARTER_MAP = {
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
}


def normalize_year_label(value):
    if pd.isna(value):
        return None

    raw = str(value).strip()
    if raw.upper() in {'NULL', 'NONE'}:
        return None
    if raw.upper() == 'TTM':
        return 'TTM'

    raw = re.sub(r'\s+', ' ', raw)
    raw = raw.replace('-', ' ').strip()

    year_match = re.search(r'(\d{4})$', raw)
    if year_match:
        year = year_match.group(1)
        month = raw[: raw.rfind(year)].strip().title()
        if month in YEAR_MONTHS.values():
            return f'{month} {year}'
        return raw

    short_year_match = re.search(r'(\d{2})$', raw)
    if short_year_match:
        year = short_year_match.group(1)
        year = '20' + year
        month = raw[: raw.rfind(short_year_match.group(1))].strip().title()
        if month in YEAR_MONTHS.values():
            return f'{month} {year}'
        return f'{month} {year}'

    return raw


def year_components(year_label):
    if year_label == 'TTM':
        return None, None, True, False, 9999

    parts = year_label.split(' ')
    if len(parts) != 2:
        return None, None, False, False, None

    month, year = parts
    quarter = QUARTER_MAP.get(month, None)
    is_half = month in {'Jun', 'Sep'}
    fiscal_year = int(year)
    quarter_num = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}.get(quarter, 0)
    sort_order = fiscal_year * 10 + quarter_num
    return fiscal_year, quarter, False, is_half, sort_order


def safe_divide(numerator, denominator):
    try:
        if np.isnan(numerator) or np.isnan(denominator):
            return np.nan
        if denominator == 0:
            return np.nan
        return numerator / denominator
    except Exception:
        return np.nan


def parse_analysis_field(value):
    if pd.isna(value):
        return None, None
    raw = str(value).strip()
    period_match = re.search(r'(\d+)\s*Years?', raw, re.IGNORECASE)
    percent_match = re.search(r'(-?\d+(?:\.\d+)?)\s*%', raw)
    period = f"{period_match.group(1)}Y" if period_match else None
    percent = float(percent_match.group(1)) if percent_match else None
    return period, percent


def clean_companies():
    path = RAW_DIR / 'companies.csv'
    df = pd.read_csv(path, dtype=str)
    df = df.rename(columns={
        'id': 'symbol',
        'nse_profile': 'nse_url',
        'bse_profile': 'bse_url',
    })
    df['company_name'] = df['company_name'].astype(str).str.strip()
    df['about_company'] = df['about_company'].astype(str).str.strip()
    df['face_value'] = pd.to_numeric(df['face_value'], errors='coerce')
    df['book_value'] = pd.to_numeric(df['book_value'], errors='coerce')
    df['roce_percentage'] = pd.to_numeric(df['roce_percentage'], errors='coerce')
    df['roe_percentage'] = pd.to_numeric(df['roe_percentage'], errors='coerce')

    if SECTOR_MAP_PATH.exists():
        sector_map = pd.read_csv(SECTOR_MAP_PATH, dtype=str)
        df = df.merge(
            sector_map[['symbol', 'sector_name', 'sector_id']],
            how='left',
            on='symbol',
        )
        df = df.rename(columns={'sector_name': 'sector'})
        if 'sector_name' in df.columns:
            df = df.drop(columns=['sector_name'])
    else:
        df['sector'] = np.nan

    clean_path = CLEAN_DIR / 'companies.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned companies to {clean_path} ({len(df)} rows)')
    return df


def clean_year_fields(df, year_column='year'):
    df[year_column] = df[year_column].apply(normalize_year_label)
    df['year_label'] = df[year_column]
    components = df['year_label'].map(lambda y: year_components(y))
    df[['fiscal_year', 'quarter', 'is_ttm', 'is_half_year', 'sort_order']] = pd.DataFrame(components.tolist(), index=df.index)
    return df


def clean_balance_sheet():
    path = RAW_DIR / 'balancesheet.csv'
    df = pd.read_csv(path)
    df = clean_year_fields(df, year_column='year')
    df['equity_capital'] = pd.to_numeric(df['equity_capital'], errors='coerce')
    df['reserves'] = pd.to_numeric(df['reserves'], errors='coerce')
    df['borrowings'] = pd.to_numeric(df['borrowings'], errors='coerce')
    df['fixed_assets'] = pd.to_numeric(df['fixed_assets'], errors='coerce')
    df['cwip'] = pd.to_numeric(df['cwip'], errors='coerce')
    df['investments'] = pd.to_numeric(df['investments'], errors='coerce')
    df['other_asset'] = pd.to_numeric(df['other_asset'], errors='coerce')
    df['total_assets'] = pd.to_numeric(df['total_assets'], errors='coerce')
    df['debt_to_equity'] = df.apply(
        lambda x: safe_divide(x['borrowings'], x['equity_capital'] + x['reserves']), axis=1
    )
    clean_path = CLEAN_DIR / 'balancesheet.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned balancesheet to {clean_path} ({len(df)} rows)')
    return df


def clean_profit_and_loss():
    path = RAW_DIR / 'profitandloss.csv'
    df = pd.read_csv(path)
    df = clean_year_fields(df, year_column='year')
    df['sales'] = pd.to_numeric(df['sales'], errors='coerce')
    df['expenses'] = pd.to_numeric(df['expenses'], errors='coerce')
    df['operating_profit'] = pd.to_numeric(df['operating_profit'], errors='coerce')
    df['interest'] = pd.to_numeric(df['interest'], errors='coerce')
    df['net_profit'] = pd.to_numeric(df['net_profit'], errors='coerce')
    df['other_income'] = pd.to_numeric(df['other_income'], errors='coerce')
    df['depreciation'] = pd.to_numeric(df['depreciation'], errors='coerce')
    df['eps'] = pd.to_numeric(df['eps'], errors='coerce')
    df['dividend_payout'] = pd.to_numeric(df['dividend_payout'], errors='coerce')
    df['net_profit_margin_pct'] = df.apply(
        lambda x: safe_divide(x['net_profit'], x['sales']) * 100, axis=1
    )
    df['expense_ratio_pct'] = df.apply(
        lambda x: safe_divide(x['expenses'], x['sales']) * 100, axis=1
    )
    df['interest_coverage'] = df.apply(
        lambda x: safe_divide(x['operating_profit'], x['interest']), axis=1
    )
    clean_path = CLEAN_DIR / 'profitandloss.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned profit and loss to {clean_path} ({len(df)} rows)')
    return df


def clean_cash_flow():
    path = RAW_DIR / 'cashflow.csv'
    df = pd.read_csv(path)
    df = clean_year_fields(df, year_column='year')
    df['operating_activity'] = pd.to_numeric(df['operating_activity'], errors='coerce')
    df['investing_activity'] = pd.to_numeric(df['investing_activity'], errors='coerce')
    df['financing_activity'] = pd.to_numeric(df['financing_activity'], errors='coerce')
    df['net_cash_flow'] = pd.to_numeric(df['net_cash_flow'], errors='coerce')
    df['free_cash_flow'] = df['operating_activity'] + df['investing_activity']
    clean_path = CLEAN_DIR / 'cashflow.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned cashflow to {clean_path} ({len(df)} rows)')
    return df


def clean_analysis():
    path = RAW_DIR / 'analysis.csv'
    df = pd.read_csv(path, dtype=str)
    records = []
    for _, row in df.iterrows():
        period_label, sa = parse_analysis_field(row.get('compounded_sales_growth'))
        _, pa = parse_analysis_field(row.get('compounded_profit_growth'))
        _, sc = parse_analysis_field(row.get('stock_price_cagr'))
        _, roe = parse_analysis_field(row.get('roe'))
        records.append({
            'symbol': row.get('company_id'),
            'period_label': period_label,
            'compounded_sales_growth_pct': sa,
            'compounded_profit_growth_pct': pa,
            'stock_price_cagr_pct': sc,
            'roe_pct': roe,
        })
    cleaned = pd.DataFrame(records)
    clean_path = CLEAN_DIR / 'analysis.csv'
    cleaned.to_csv(clean_path, index=False)
    print(f'Saved cleaned analysis to {clean_path} ({len(cleaned)} rows)')
    return cleaned


def clean_pros_and_cons():
    path = RAW_DIR / 'prosandcons.csv'
    df = pd.read_csv(path, dtype=str)
    rows = []
    for _, row in df.iterrows():
        company_id = row.get('company_id')
        pro_text = str(row.get('pros', '')).strip()
        con_text = str(row.get('cons', '')).strip()
        if pro_text:
            rows.append({
                'symbol': company_id,
                'is_pro': True,
                'category': 'PRO',
                'text': pro_text,
                'source': 'MANUAL',
                'confidence': 1.0,
                'generated_at': pd.NA,
            })
        if con_text:
            rows.append({
                'symbol': company_id,
                'is_pro': False,
                'category': 'CON',
                'text': con_text,
                'source': 'MANUAL',
                'confidence': 1.0,
                'generated_at': pd.NA,
            })
    cleaned = pd.DataFrame(rows)
    clean_path = CLEAN_DIR / 'prosandcons.csv'
    cleaned.to_csv(clean_path, index=False)
    print(f'Saved cleaned pros and cons to {clean_path} ({len(cleaned)} rows)')
    return cleaned


def clean_documents():
    path = RAW_DIR / 'documents.csv'
    df = pd.read_csv(path, dtype=str)
    df = df.rename(columns={'Year': 'document_year', 'Annual_Report': 'document_link'})
    df['document_year'] = df['document_year'].astype(str).str.strip()
    clean_path = CLEAN_DIR / 'documents.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned documents to {clean_path} ({len(df)} rows)')
    return df


def main():
    print('Starting clean and transform...')
    clean_companies()
    clean_balance_sheet()
    clean_profit_and_loss()
    clean_cash_flow()
    clean_analysis()
    clean_pros_and_cons()
    clean_documents()
    print('Clean and transform completed.')


if __name__ == '__main__':
    main()
""",
    'etl/03_load_to_warehouse.py': """import os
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
            conn.execute(text(f'CREATE DATABASE \"{PG_DATABASE}\"'))
        else:
            print(f"Database '{PG_DATABASE}' already exists.")
    root_engine.dispose()


def get_engine():
    return create_engine(build_url(PG_DATABASE), future=True)


def create_schema(engine):
    schema_sql = \"\"\"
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
\"\"\"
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
""",
}

for path, content in scripts.items():
    Path(path).write_text(content, encoding='utf-8')
print('Wrote ETL script files')
