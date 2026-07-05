import re
from pathlib import Path

import numpy as np
import pandas as pd

RAW_DIR = Path('data/raw')
CLEAN_DIR = Path('data/clean')
SECTOR_MAP_PATH = Path('data/sector_mapping.csv')

CLEAN_DIR.mkdir(parents=True, exist_ok=True)

YEAR_MONTHS = {
    'JAN': 'Jan',
    'FEB': 'Feb',
    'MAR': 'Mar',
    'APR': 'Apr',
    'MAY': 'May',
    'JUN': 'Jun',
    'JUL': 'Jul',
    'AUG': 'Aug',
    'SEP': 'Sep',
    'OCT': 'Oct',
    'NOV': 'Nov',
    'DEC': 'Dec',
}

QUARTER_MAP = {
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
}


def normalize_year_label(value):
    if pd.isna(value):
        return None

    raw = str(value).strip()
    if raw.upper() in {'NULL', 'NONE'}:
        return None
    if raw.upper() == 'TTM':
        return 'TTM'

    raw = re.sub(r'\s+', ' ', raw)
    raw = raw.replace('-', ' ').strip()

    year_match = re.search(r'(\d{4})$', raw)
    if year_match:
        year = year_match.group(1)
        month = raw[: raw.rfind(year)].strip().title()
        if month in YEAR_MONTHS.values():
            return f'{month} {year}'
        return raw

    short_year_match = re.search(r'(\d{2})$', raw)
    if short_year_match:
        year = short_year_match.group(1)
        year = '20' + year
        month = raw[: raw.rfind(short_year_match.group(1))].strip().title()
        if month in YEAR_MONTHS.values():
            return f'{month} {year}'
        return f'{month} {year}'

    return raw


def year_components(year_label):
    if year_label == 'TTM':
        return None, None, True, False, 9999

    parts = year_label.split(' ')
    if len(parts) != 2:
        return None, None, False, False, None

    month, year = parts
    quarter = QUARTER_MAP.get(month, None)
    is_half = month in {'Jun', 'Sep'}
    fiscal_year = int(year)
    quarter_num = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}.get(quarter, 0)
    sort_order = fiscal_year * 10 + quarter_num
    return fiscal_year, quarter, False, is_half, sort_order


def safe_divide(numerator, denominator):
    try:
        if np.isnan(numerator) or np.isnan(denominator):
            return np.nan
        if denominator == 0:
            return np.nan
        return numerator / denominator
    except Exception:
        return np.nan


def parse_analysis_field(value):
    if pd.isna(value):
        return None, None
    raw = str(value).strip()
    period_match = re.search(r'(\d+)\s*Years?', raw, re.IGNORECASE)
    percent_match = re.search(r'(-?\d+(?:\.\d+)?)\s*%', raw)
    period = f"{period_match.group(1)}Y" if period_match else None
    percent = float(percent_match.group(1)) if percent_match else None
    return period, percent


def clean_companies():
    path = RAW_DIR / 'companies.csv'
    df = pd.read_csv(path, dtype=str)
    df = df.rename(columns={
        'id': 'symbol',
        'nse_profile': 'nse_url',
        'bse_profile': 'bse_url',
    })
    df['company_name'] = df['company_name'].astype(str).str.strip()
    df['about_company'] = df['about_company'].astype(str).str.strip()
    df['face_value'] = pd.to_numeric(df['face_value'], errors='coerce')
    df['book_value'] = pd.to_numeric(df['book_value'], errors='coerce')
    df['roce_percentage'] = pd.to_numeric(df['roce_percentage'], errors='coerce')
    df['roe_percentage'] = pd.to_numeric(df['roe_percentage'], errors='coerce')

    if SECTOR_MAP_PATH.exists():
        sector_map = pd.read_csv(SECTOR_MAP_PATH, dtype=str)
        df = df.merge(
            sector_map[['symbol', 'sector_name', 'sector_id']],
            how='left',
            on='symbol',
        )
        df = df.rename(columns={'sector_name': 'sector'})
        if 'sector_name' in df.columns:
            df = df.drop(columns=['sector_name'])
    else:
        df['sector'] = np.nan

    clean_path = CLEAN_DIR / 'companies.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned companies to {clean_path} ({len(df)} rows)')
    return df


def clean_year_fields(df, year_column='year'):
    df[year_column] = df[year_column].apply(normalize_year_label)
    df['year_label'] = df[year_column]
    components = df['year_label'].map(lambda y: year_components(y))
    df[['fiscal_year', 'quarter', 'is_ttm', 'is_half_year', 'sort_order']] = pd.DataFrame(components.tolist(), index=df.index)
    return df


def clean_balance_sheet():
    path = RAW_DIR / 'balancesheet.csv'
    df = pd.read_csv(path)
    df = clean_year_fields(df, year_column='year')
    df['equity_capital'] = pd.to_numeric(df['equity_capital'], errors='coerce')
    df['reserves'] = pd.to_numeric(df['reserves'], errors='coerce')
    df['borrowings'] = pd.to_numeric(df['borrowings'], errors='coerce')
    df['fixed_assets'] = pd.to_numeric(df['fixed_assets'], errors='coerce')
    df['cwip'] = pd.to_numeric(df['cwip'], errors='coerce')
    df['investments'] = pd.to_numeric(df['investments'], errors='coerce')
    df['other_asset'] = pd.to_numeric(df['other_asset'], errors='coerce')
    df['total_assets'] = pd.to_numeric(df['total_assets'], errors='coerce')
    df['debt_to_equity'] = df.apply(
        lambda x: safe_divide(x['borrowings'], x['equity_capital'] + x['reserves']), axis=1
    )
    clean_path = CLEAN_DIR / 'balancesheet.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned balancesheet to {clean_path} ({len(df)} rows)')
    return df


def clean_profit_and_loss():
    path = RAW_DIR / 'profitandloss.csv'
    df = pd.read_csv(path)
    df = clean_year_fields(df, year_column='year')
    df['sales'] = pd.to_numeric(df['sales'], errors='coerce')
    df['expenses'] = pd.to_numeric(df['expenses'], errors='coerce')
    df['operating_profit'] = pd.to_numeric(df['operating_profit'], errors='coerce')
    df['interest'] = pd.to_numeric(df['interest'], errors='coerce')
    df['net_profit'] = pd.to_numeric(df['net_profit'], errors='coerce')
    df['other_income'] = pd.to_numeric(df['other_income'], errors='coerce')
    df['depreciation'] = pd.to_numeric(df['depreciation'], errors='coerce')
    df['eps'] = pd.to_numeric(df['eps'], errors='coerce')
    df['dividend_payout'] = pd.to_numeric(df['dividend_payout'], errors='coerce')
    df['net_profit_margin_pct'] = df.apply(
        lambda x: safe_divide(x['net_profit'], x['sales']) * 100, axis=1
    )
    df['expense_ratio_pct'] = df.apply(
        lambda x: safe_divide(x['expenses'], x['sales']) * 100, axis=1
    )
    df['interest_coverage'] = df.apply(
        lambda x: safe_divide(x['operating_profit'], x['interest']), axis=1
    )
    clean_path = CLEAN_DIR / 'profitandloss.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned profit and loss to {clean_path} ({len(df)} rows)')
    return df


def clean_cash_flow():
    path = RAW_DIR / 'cashflow.csv'
    df = pd.read_csv(path)
    df = clean_year_fields(df, year_column='year')
    df['operating_activity'] = pd.to_numeric(df['operating_activity'], errors='coerce')
    df['investing_activity'] = pd.to_numeric(df['investing_activity'], errors='coerce')
    df['financing_activity'] = pd.to_numeric(df['financing_activity'], errors='coerce')
    df['net_cash_flow'] = pd.to_numeric(df['net_cash_flow'], errors='coerce')
    df['free_cash_flow'] = df['operating_activity'] + df['investing_activity']
    clean_path = CLEAN_DIR / 'cashflow.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned cashflow to {clean_path} ({len(df)} rows)')
    return df


def clean_analysis():
    path = RAW_DIR / 'analysis.csv'
    df = pd.read_csv(path, dtype=str)
    records = []
    for _, row in df.iterrows():
        period_label, sa = parse_analysis_field(row.get('compounded_sales_growth'))
        _, pa = parse_analysis_field(row.get('compounded_profit_growth'))
        _, sc = parse_analysis_field(row.get('stock_price_cagr'))
        _, roe = parse_analysis_field(row.get('roe'))
        records.append({
            'symbol': row.get('company_id'),
            'period_label': period_label,
            'compounded_sales_growth_pct': sa,
            'compounded_profit_growth_pct': pa,
            'stock_price_cagr_pct': sc,
            'roe_pct': roe,
        })
    cleaned = pd.DataFrame(records)
    clean_path = CLEAN_DIR / 'analysis.csv'
    cleaned.to_csv(clean_path, index=False)
    print(f'Saved cleaned analysis to {clean_path} ({len(cleaned)} rows)')
    return cleaned


def clean_pros_and_cons():
    path = RAW_DIR / 'prosandcons.csv'
    df = pd.read_csv(path, dtype=str)
    rows = []
    for _, row in df.iterrows():
        company_id = row.get('company_id')
        pro_text = str(row.get('pros', '')).strip()
        con_text = str(row.get('cons', '')).strip()
        if pro_text:
            rows.append({
                'symbol': company_id,
                'is_pro': True,
                'category': 'PRO',
                'text': pro_text,
                'source': 'MANUAL',
                'confidence': 1.0,
                'generated_at': pd.NA,
            })
        if con_text:
            rows.append({
                'symbol': company_id,
                'is_pro': False,
                'category': 'CON',
                'text': con_text,
                'source': 'MANUAL',
                'confidence': 1.0,
                'generated_at': pd.NA,
            })
    cleaned = pd.DataFrame(rows)
    clean_path = CLEAN_DIR / 'prosandcons.csv'
    cleaned.to_csv(clean_path, index=False)
    print(f'Saved cleaned pros and cons to {clean_path} ({len(cleaned)} rows)')
    return cleaned


def clean_documents():
    path = RAW_DIR / 'documents.csv'
    df = pd.read_csv(path, dtype=str)
    df = df.rename(columns={'Year': 'document_year', 'Annual_Report': 'document_link'})
    df['document_year'] = df['document_year'].astype(str).str.strip()
    clean_path = CLEAN_DIR / 'documents.csv'
    df.to_csv(clean_path, index=False)
    print(f'Saved cleaned documents to {clean_path} ({len(df)} rows)')
    return df


def main():
    print('Starting clean and transform...')
    clean_companies()
    clean_balance_sheet()
    clean_profit_and_loss()
    clean_cash_flow()
    clean_analysis()
    clean_pros_and_cons()
    clean_documents()
    print('Clean and transform completed.')


if __name__ == '__main__':
    main()
