# B100 Intelligence Fundamental Analysis For Stock Market Listed Companies

This project contains the complete End-to-End ETL (Extract, Transform, Load) pipeline for building a PostgreSQL-based Data Warehouse that powers the **B100 Intelligence Fundamental Analysis Dashboard**.

The data model extracts raw financial metrics (from Excel sources or SQL inserts) of listed companies, performs data cleansing and normalization, structures it into a Dimensional Data Model (Star Schema), and loads it into a PostgreSQL data warehouse. This data warehouse is designed to directly connect with Power BI to generate financial insights.

---

## 🏗️ Project Architecture

```mermaid
graph TD
    A[Excel Data Sources / SQL Dump] --> B[01_extract_from_mysql.py]
    B -->|Raw CSVs| C[data/raw/]
    C --> D[02_clean_and_transform.py]
    D -->|Clean CSVs| E[data/clean/]
    E --> F[03_load_to_warehouse.py]
    F -->|Insert / Upsert| G[PostgreSQL Warehouse]
    G --> H[PowerBI Dashboards]
```

### 📁 Directory Structure
*   **`etl/`**: Core ETL pipeline scripts.
    *   [`01_extract_from_mysql.py`](file:///c:/Users/konar/Downloads/2ND%20PROJECT/b100_intelligence/etl/01_extract_from_mysql.py): Extracts raw data from SQL dump or Excel sheets into raw CSVs.
    *   [`02_clean_and_transform.py`](file:///c:/Users/konar/Downloads/2ND%20PROJECT/b100_intelligence/etl/02_clean_and_transform.py): Cleans financial fields, parses time series labels, normalizes labels, maps sectors, and computes financial ratios.
    *   [`03_load_to_warehouse.py`](file:///c:/Users/konar/Downloads/2ND%20PROJECT/b100_intelligence/etl/03_load_to_warehouse.py): Sets up the PostgreSQL database schema and views, cleans/types rows, and performs upsert (ON CONFLICT DO UPDATE) operations to the database.
*   **`data/`**: Storage for raw and cleaned datasets.
    *   `data/raw/`: Extracted CSV files and source SQL dumps.
    *   `data/clean/`: Cleaned CSV files ready to be loaded to the database.
    *   `sector_mapping.csv`: Maps stock symbols to industry sectors.
*   **`warehouse/`**: SQL scripts for the database.
    *   [`schema.sql`](file:///c:/Users/konar/Downloads/2ND%20PROJECT/b100_intelligence/warehouse/schema.sql): Table definitions.
    *   [`views.sql`](file:///c:/Users/konar/Downloads/2ND%20PROJECT/b100_intelligence/warehouse/views.sql): SQL Views for Power BI.
*   **`powerbi/`**: Holds 7 Power BI files representing modular sheets of the financial dashboard.
*   **`ml/`**: Machine learning sub-module for generating credit ratings or financial health scores (e.g. `company_health_score.py`).
*   **`requirements.txt`**: Python dependencies.

---

## 📊 Data Warehouse Dimensional Model (Star Schema)

The database schema is structured as a star schema optimized for fast analytical queries:

### Dimension Tables:
1.  **`dim_company`**: Core company metadata (symbol, company name, website, face value, book value, description, etc.).
2.  **`dim_sector`**: Sector classification (sector name, sector code, description).
3.  **`dim_year`**: Time dimension handling fiscal years, quarters, half-years, TTM (Trailing Twelve Months), and sort ordering.
4.  **`dim_health_label`**: Classifies company health scores into categories (EXCELLENT, GOOD, AVERAGE, WEAK, POOR).

### Fact Tables:
1.  **`fact_balance_sheet`**: Contains balance sheet metrics (reserves, borrowings, assets, debt-to-equity ratio).
2.  **`fact_profit_loss`**: Contains income statement metrics (sales, operating profit, net profit, EPS, dividend payout, net profit margin, interest coverage).
3.  **`fact_cash_flow`**: Contains cash flow details (operating, investing, financing, free cash flow).
4.  **`fact_analysis`**: Compounded growth and CAGR analysis over various periods.
5.  **`fact_pros_cons`**: Qualitative financial strengths (PROs) and weaknesses (CONs) analysis.
6.  **`fact_documents`**: Links to annual report PDF files/links per company.

---

## 🛠️ Getting Started & Setup

### 1. Prerequisites
Ensure you have the following installed:
*   Python 3.12+ (or 3.14+)
*   PostgreSQL Database Server

### 2. Configure Environment Variables
The ETL pipeline loads database credentials from environment variables. Set them in your shell or `.env` file:
```cmd
set PGUSER=postgres
set PGPASSWORD=your_password
set PGHOST=localhost
set PGPORT=5432
set PGDATABASE=b100_intelligence
```

### 3. Virtual Environment & Dependencies
Create a virtual environment, activate it, and install python dependencies:
```bash
# Create venv
python -m venv venv

# Activate venv (Windows)
.\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 4. Running the Pipeline
You can run the ETL scripts sequentially:
```bash
# Step 1: Extract data
python etl/01_extract_from_mysql.py

# Step 2: Clean and Transform data
python etl/02_clean_and_transform.py

# Step 3: Load into PostgreSQL Warehouse
python etl/03_load_to_warehouse.py
```

---

## 🧼 Code Base Fixes & Improvements
Several bugs in the original codebase were fixed to ensure execution correctness:
1.  **Nested String Syntax Error**: Fixed a critical `SyntaxError` in the `temp_write_etl_files.py` string templates where unescaped inner triple quotes (`"""`) were breaking the dictionary compilation.
2.  **Sector Merge Logic Bug**: In `02_clean_and_transform.py`, fixed the sector map merge keys from matching `left_on='symbol'` and `right_on='sector_name'` to correct `on='symbol'`.
3.  **Duplicate Column Drop Bug**: Removed a redundant `df.drop(columns=['sector_name'])` statement that caused a `KeyError` after the column was already renamed to `'sector'`.
4.  **Database nan to NULL Mapping**: Updated `upsert_dataframe` in `03_load_to_warehouse.py` to cleanly map pandas `np.nan` values to native Python `None` to prevent PostgreSQL `NumericValueOutOfRange` (integer out of range) exceptions.
5.  **Virtual Environment Restoration**: Recreated a clean local virtual environment `venv` from scratch, resolving broken absolute paths referencing files from a different machine directory structure.
6.  **Placeholder Creation**: Cleaned directories that were incorrectly initialized as folders instead of files (`README.md`, `gitignore`, `requirements.txt`).
