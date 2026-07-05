import pandas as pd
from pathlib import Path

company_symbols = set(pd.read_csv(Path('data/clean/companies.csv'), dtype=str)['symbol'].dropna().astype(str).tolist())
all_symbols = set()
for f in [
    Path('data/clean/balancesheet.csv'),
    Path('data/clean/profitandloss.csv'),
    Path('data/clean/cashflow.csv'),
    Path('data/clean/analysis.csv'),
    Path('data/clean/prosandcons.csv'),
    Path('data/clean/documents.csv'),
]:
    df = pd.read_csv(f, dtype=str)
    syms = []
    if 'symbol' in df.columns:
        syms = df['symbol'].dropna().astype(str).tolist()
    elif 'company_id' in df.columns:
        syms = df['company_id'].dropna().astype(str).tolist()
    print(f.name, 'rows', len(df), 'symbol cols', 'symbol' in df.columns, 'company_id cols', 'company_id' in df.columns, 'unique symbols', len(set(syms)))
    all_symbols.update(syms)

missing = sorted(all_symbols - company_symbols)
print('company count', len(company_symbols))
print('fact symbol count', len(all_symbols))
print('missing count', len(missing))
print('missing symbols:', missing)
