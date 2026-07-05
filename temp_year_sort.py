import pandas as pd
import re
from pathlib import Path

rows = []
for path in [Path('data/clean/balancesheet.csv'), Path('data/clean/profitandloss.csv'), Path('data/clean/cashflow.csv'), Path('data/clean/documents.csv')]:
    df = pd.read_csv(path)
    if 'year_label' in df.columns:
        rows.extend(df['year_label'].astype(str).tolist())
    if 'document_year' in df.columns:
        rows.extend(df['document_year'].astype(str).tolist())

labels = sorted({x.strip() for x in rows if x.strip() and x.strip().lower() != 'nan'})


def normalize_year_label(value):
    import re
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
        is_half_year = month in {'Jun','Sep'}
        sort_order = fiscal_year * 10 + {'Q1':1,'Q2':2,'Q3':3,'Q4':4}[quarter]
        return fiscal_year, quarter, False, is_half_year, sort_order
    if label.isdigit():
        fiscal_year = int(label)
        return fiscal_year, None, False, False, fiscal_year
    return None, None, False, False, None

for label in labels:
    nl = normalize_year_label(label)
    comps = year_components(nl)
    print(label, '->', nl, '->', comps)
