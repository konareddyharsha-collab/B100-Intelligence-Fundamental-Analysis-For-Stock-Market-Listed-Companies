import os
from sqlalchemy import create_engine, text

PG_USER = os.getenv('PGUSER', 'postgres')
PG_PASSWORD = os.getenv('PGPASSWORD', 'Harsha@1315')
PG_HOST = os.getenv('PGHOST', 'localhost')
PG_PORT = os.getenv('PGPORT', '5432')
PG_DATABASE = os.getenv('PGDATABASE', 'b100_intelligence')

from urllib.parse import quote_plus
password = quote_plus(PG_PASSWORD)
url = f'postgresql+psycopg2://{PG_USER}:{password}@{PG_HOST}:{PG_PORT}/{PG_DATABASE}'
engine = create_engine(url)
with engine.connect() as conn:
    result = conn.execute(text("SELECT column_name, data_type, character_maximum_length FROM information_schema.columns WHERE table_name='dim_year' ORDER BY ordinal_position"))
    for row in result:
        print(row)
    result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_name='dim_year'"))
    print('table exists', result.fetchone() is not None)
