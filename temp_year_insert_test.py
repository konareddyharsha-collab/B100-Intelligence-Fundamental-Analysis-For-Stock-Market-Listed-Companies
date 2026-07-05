import os
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text

PG_USER = os.getenv('PGUSER', 'postgres')
PG_PASSWORD = os.getenv('PGPASSWORD', 'Harsha@1315')
PG_HOST = os.getenv('PGHOST', 'localhost')
PG_PORT = os.getenv('PGPORT', '5432')
PG_DATABASE = os.getenv('PGDATABASE', 'b100_intelligence')

password = quote_plus(PG_PASSWORD)
url = f'postgresql+psycopg2://{PG_USER}:{password}@{PG_HOST}:{PG_PORT}/{PG_DATABASE}'
engine = create_engine(url, future=True)
with engine.begin() as conn:
    conn.execute(text("INSERT INTO dim_year (year_label,fiscal_year,quarter,is_ttm,is_half_year,sort_order) VALUES ('2024.5', 20245, NULL, FALSE, FALSE, 20245) ON CONFLICT (year_label) DO UPDATE SET fiscal_year=EXCLUDED.fiscal_year, quarter=EXCLUDED.quarter, is_ttm=EXCLUDED.is_ttm, is_half_year=EXCLUDED.is_half_year, sort_order=EXCLUDED.sort_order"))
    print('insert ok')
