import os
from urllib.parse import quote_plus
from pathlib import Path
import pandas as pd
import re
from sqlalchemy import create_engine, text

PG_USER = os.getenv('PGUSER', 'postgres')
PG_PASSWORD = os.getenv('PGPASSWORD', 'Harsha@1315')
PG_HOST = os.getenv('PGHOST', 'localhost')
PG_PORT = os.getenv('PGPORT', '5432')
PG_DATABASE = os.getenv('PGDATABASE', 'b100_intelligence')

password = quote_plus(PG_PASSWORD)
url = f'postgresql+psycopg2://{PG_USER}:{password}@{PG_HOST}:{PG_PORT}/{PG_DATABASE}'
engine = create_engine(url, future=True)


def normalize_year_label(value):
    if pd.isna(value):
        return None
    raw = str(value).strip()
    raw = raw.replace('.', '').replace('-', ' ').replace('/', ' ').replace('_', ' ')
    if raw.upper() == 'TTM':
        return 'TTM'
    if raw.upper().startswith('Q'):
        return raw.upper()
    if re.match(r'^[A-Za-z]{3}\s*\d{4}$', raw):
        return raw.title()
    if re.match(r'^\d{4}$', raw):
        return raw
    if m := re.match(r'^(\d{4})\s*(?:-\s*)?(\d{2})$', raw):
        year = int(m.group(1))
        return str(year)
    return raw


def year_components(label):
    if label == 'TTM':
        return None, None, True, False, 9999
    parts = label.split(' ')
    if len(parts) == 2 and parts[0] in {'Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'}:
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
        is_half_year = month in {'Jun', 'Sep'}
        sort_order = fiscal_year * 10 + {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}[quarter]
        return fiscal_year, quarter, False, is_half_year, sort_order
    if label.isdigit():
        fiscal_year = int(label)
        return fiscal_year, None, False, False, fiscal_year
    return None, None, False, False, None

labels = pd.concat([
    pd.read_csv(Path('data/clean/balancesheet.csv'))['year_label'],
    pd.read_csv(Path('data/clean/profitandloss.csv'))['year_label'],
    pd.read_csv(Path('data/clean/cashflow.csv'))['year_label'],
    pd.read_csv(Path('data/clean/documents.csv'))['document_year'].astype(str),
], ignore_index=True)
labels = labels.dropna().astype(str).str.strip()
labels = labels[labels != 'nan']
labels = sorted(set(labels))
rows = []
for label in labels:
    normalized = normalize_year_label(label)
    fiscal_year, quarter, is_ttm, is_half_year, sort_order = year_components(normalized)
    rows.append({'year_label': normalized, 'fiscal_year': fiscal_year, 'quarter': quarter, 'is_ttm': is_ttm, 'is_half_year': is_half_year, 'sort_order': sort_order})

with engine.begin() as conn:
    for row in rows:
        try:
            conn.execute(text("INSERT INTO dim_year (year_label, fiscal_year, quarter, is_ttm, is_half_year, sort_order) VALUES (:year_label, :fiscal_year, :quarter, :is_ttm, :is_half_year, :sort_order) ON CONFLICT (year_label) DO UPDATE SET fiscal_year = EXCLUDED.fiscal_year, quarter = EXCLUDED.quarter, is_ttm = EXCLUDED.is_ttm, is_half_year = EXCLUDED.is_half_year, sort_order = EXCLUDED.sort_order"), row)
        except Exception as exc:
            print('failed row', row)
            raise
    print('rows inserted', len(rows))
