# Project 1 — Finance Data Pipeline (AWS)

An end-to-end cloud data engineering pipeline simulating a synthetic bank's data infrastructure on AWS (region: ap-south-1).

## Architecture

```
RDS MySQL → DMS (Full Load) → S3 (raw CSV)
                                    ↓
                             Glue ETL Job (PySpark)
                             - rename columns
                             - remove duplicates
                             - clean nulls
                             - filter invalid records
                                    ↓
                             S3 (curated Parquet, partitioned by year/month)
                                    ↓
                             Glue Data Catalog (finance_curated_db)
                                    ↓
                             Athena SQL queries
```

## AWS Services Used

| Service | Purpose |
|---|---|
| RDS MySQL | Source database |
| DMS | Full load migration from RDS to S3 |
| S3 | Data lake (raw + curated layers) |
| Glue ETL | PySpark data cleaning and transformation |
| Glue Data Catalog | Metadata store for curated Parquet data |
| Athena | SQL analytics on curated data |
| IAM | Roles and permissions for Glue and DMS |
| CloudWatch | Glue job logs |

## Dataset

Synthetic banking data with deliberately injected data quality issues:

| Table | Rows | Issues injected |
|---|---|---|
| customers | 1,000 | nulls, near-duplicates, dirty casing/whitespace |
| accounts | 1,500 | negative balances, outlier balances, dirty casing |
| transactions | 10,000 | negative amounts, orphaned records, outlier amounts, dirty casing |

## S3 Structure

```
project-1-finance-data/
├── raw/                        ← DMS output (CSV, no headers)
│   └── finance_db/
│       ├── customers/
│       ├── accounts/
│       └── transactions/
├── curated/                    ← Glue ETL output (Parquet)
│   ├── customers/
│   ├── accounts/
│   └── transactions/
│       ├── year=2021/
│       ├── year=2022/
│       └── ...
└── athena-results/             ← Athena query results
```

## Local Setup

```bash
git clone https://github.com/<your-username>/project1-finance-etl.git
cd project1-finance-etl
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# fill in your RDS credentials in .env
```

## Running the Scripts

Test RDS connection:
```bash
python connection_test.py
```

Generate and load synthetic data into RDS:
```bash
python generate_data.py
```

## Glue ETL Job

The PySpark script reads raw CSVs directly from S3, cleans the data, and writes partitioned Parquet to the curated layer. See `glue_etl_job.py` for the full script.

## Athena Sample Queries

Transaction volume by month:
```sql
SELECT year, month, COUNT(*) as total_transactions, ROUND(SUM(amount), 2) as total_amount
FROM finance_curated_db.transactions
WHERE year = 2024
GROUP BY year, month
ORDER BY month;
```

High-value transactions:
```sql
SELECT transaction_id, account_id, amount, transaction_date, merchant_name
FROM finance_curated_db.transactions
WHERE amount > 50000
ORDER BY amount DESC;
```

Customer balances:
```sql
SELECT c.customer_id, c.first_name, c.last_name, a.account_type, a.balance
FROM finance_curated_db.customers c
JOIN finance_curated_db.accounts a ON c.customer_id = a.customer_id
WHERE a.balance > 100000
ORDER BY a.balance DESC;
```
