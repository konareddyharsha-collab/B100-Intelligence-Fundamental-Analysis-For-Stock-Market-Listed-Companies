import pandas as pd
from pathlib import Path
companies = pd.read_excel(Path('data/companies.xlsx'), header=1)
print(companies['id'].tolist())
