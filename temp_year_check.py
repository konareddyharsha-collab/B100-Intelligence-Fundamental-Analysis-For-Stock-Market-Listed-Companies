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
print('total labels', len(labels))
for label in labels:
    raw = label.strip()
    if raw.upper() == 'TTM':
        nl = 'TTM'
    elif raw.upper().startswith('Q'):
        nl = raw.upper()
    elif re.match(r'^[A-Za-z]{3}\s*\d{4}$', raw):
        nl = raw.title()
    elif re.match(r'^\d{4}$', raw):
        nl = raw
    elif m := re.match(r'^(\d{4})\s*(?:-\s*)?(\d{2})$', raw):
        nl = str(int(m.group(1)))
    else:
        nl = raw
    print(label, '->', nl)
