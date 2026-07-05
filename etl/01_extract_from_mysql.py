import csv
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

        if ch == '\\':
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
            if ch == '\\':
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
