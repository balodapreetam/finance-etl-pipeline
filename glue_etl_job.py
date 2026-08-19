import sys
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.sql import functions as F

args = getResolvedOptions(sys.argv, ['JOB_NAME'])
sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

RAW = "s3://project-1-finance-data/raw/finance_db/"
OUTPUT = "s3://project-1-finance-data/curated/"

# ── Read raw CSVs directly from S3 ───────────────────────────────────────────
customers_raw    = spark.read.csv(RAW + "customers/",    header=False, inferSchema=True)
accounts_raw     = spark.read.csv(RAW + "accounts/",     header=False, inferSchema=True)
transactions_raw = spark.read.csv(RAW + "transactions/", header=False, inferSchema=True)

# ── Rename columns ────────────────────────────────────────────────────────────
customers = customers_raw.toDF(
    "customer_id", "first_name", "last_name", "email",
    "phone", "date_of_birth", "city", "state", "created_at"
)

accounts = accounts_raw.toDF(
    "account_id", "customer_id", "account_type", "account_status",
    "balance", "opened_date"
)

transactions = transactions_raw.toDF(
    "transaction_id", "account_id", "transaction_type", "amount",
    "transaction_status", "transaction_date", "merchant_name", "description"
)

# ── Clean customers ───────────────────────────────────────────────────────────
customers = customers.dropDuplicates() \
    .withColumn("first_name", F.trim(F.initcap(F.col("first_name")))) \
    .withColumn("last_name",  F.trim(F.initcap(F.col("last_name")))) \
    .withColumn("email",      F.lower(F.trim(F.col("email")))) \
    .fillna({"email": "unknown@unknown.com", "phone": "0000000000",
             "city": "Unknown", "state": "Unknown"})

# ── Clean accounts ────────────────────────────────────────────────────────────
valid_customer_ids = [r.customer_id for r in customers.select("customer_id").collect()]

accounts = accounts.dropDuplicates() \
    .withColumn("account_type",   F.trim(F.initcap(F.col("account_type")))) \
    .withColumn("account_status", F.trim(F.initcap(F.col("account_status")))) \
    .filter(F.col("balance").isNotNull()) \
    .filter(F.col("customer_id").isin(valid_customer_ids))

# ── Clean transactions ────────────────────────────────────────────────────────
valid_account_ids = [r.account_id for r in accounts.select("account_id").collect()]

transactions = transactions.dropDuplicates() \
    .withColumn("transaction_type",   F.trim(F.initcap(F.col("transaction_type")))) \
    .withColumn("transaction_status", F.trim(F.initcap(F.col("transaction_status")))) \
    .withColumn("merchant_name",      F.trim(F.col("merchant_name"))) \
    .withColumn("description",        F.trim(F.col("description"))) \
    .fillna({"merchant_name": "Unknown", "description": "No description"}) \
    .filter(F.col("amount") > 0) \
    .filter(F.col("account_id").isin(valid_account_ids)) \
    .withColumn("transaction_date", F.to_timestamp(F.col("transaction_date"))) \
    .withColumn("year",  F.year(F.col("transaction_date"))) \
    .withColumn("month", F.month(F.col("transaction_date")))

# ── Write curated Parquet to S3 ───────────────────────────────────────────────
customers.write.mode("overwrite").parquet(OUTPUT + "customers/")
accounts.write.mode("overwrite").parquet(OUTPUT + "accounts/")
transactions.write.mode("overwrite") \
    .partitionBy("year", "month") \
    .parquet(OUTPUT + "transactions/")

job.commit()
