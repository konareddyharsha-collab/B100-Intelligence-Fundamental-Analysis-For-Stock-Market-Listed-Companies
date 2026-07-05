import pandas as pd
from pathlib import Path
files = [
    Path('data/companies.xlsx'),
    Path('data/balancesheet.xlsx'),
    Path('data/profitandloss.xlsx'),
    Path('data/cashflow.xlsx'),
    Path('data/analysis.xlsx'),
    Path('data/prosandcons.xlsx'),
    Path('data/documents.xlsx'),
]
for f in files:
    print('\nFILE', f)
    df = pd.read_excel(f, header=1)
    print('shape', df.shape)
    print('columns', df.columns.tolist())
    print(df.head(3).to_dict(orient='records'))
