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
with engine.connect() as conn:
    result = conn.execute(text("SELECT a.attname, format_type(a.atttypid, a.atttypmod) AS type FROM pg_attribute a JOIN pg_class c ON a.attrelid = c.oid WHERE c.relname = 'dim_year' AND a.attnum > 0 ORDER BY a.attnum"))
    for row in result:
        print(row)
