import os
import random
import logging
from datetime import date, datetime, timedelta

import mysql.connector
from faker import Faker
from dotenv import load_dotenv

# ── Configuration ────────────────────────────────────────────────────────────
NUM_CUSTOMERS    = 1_000
NUM_ACCOUNTS     = 1_500
NUM_TRANSACTIONS = 10_000

# Dirty-data injection rates (0.0 – 1.0)
NULL_RATE        = 0.05   # 5 % of nullable fields set to NULL
DUPLICATE_RATE   = 0.02   # 2 % of customers are near-duplicates
OUTLIER_RATE     = 0.03   # 3 % of transactions have outlier amounts

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

load_dotenv()
fake = Faker("en_IN")   # Indian locale — matches ap-south-1 RDS
random.seed(42)

# ── DB connection ─────────────────────────────────────────────────────────────
def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
    )

# ── Helpers ───────────────────────────────────────────────────────────────────
def maybe_null(value, rate=NULL_RATE):
    """Return None instead of value with probability `rate`."""
    return None if random.random() < rate else value

def dirty_text(text):
    """Randomly apply casing / whitespace dirt to a string."""
    r = random.random()
    if r < 0.10:
        return text.upper()
    if r < 0.20:
        return text.lower()
    if r < 0.30:
        return "  " + text + "  "   # extra whitespace
    return text

def rand_date(start: date, end: date) -> date:
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))

# ── Generators ────────────────────────────────────────────────────────────────
def generate_customers(n: int) -> list[tuple]:
    """
    Returns list of tuples matching columns:
    (customer_id, first_name, last_name, email, phone, date_of_birth, city, state)
    created_at has a DEFAULT so we omit it.
    """
    account_types   = ["Savings", "Current", "Salary", "Fixed Deposit", "Recurring Deposit"]
    indian_states   = [
        "Maharashtra", "Karnataka", "Tamil Nadu", "Delhi", "Uttar Pradesh",
        "Gujarat", "Rajasthan", "West Bengal", "Telangana", "Kerala",
    ]

    rows = []
    for i in range(1, n + 1):
        first = dirty_text(fake.first_name())
        last  = dirty_text(fake.last_name())
        dob   = rand_date(date(1950, 1, 1), date(2000, 12, 31))

        # Introduce near-duplicate: copy a previous row with slight variation
        if i > 10 and random.random() < DUPLICATE_RATE:
            base = rows[random.randint(0, len(rows) - 1)]
            rows.append((
                i,
                base[1],                        # same first name
                base[2],                        # same last name
                maybe_null(fake.email()),       # different email
                maybe_null(base[4]),            # same phone (duplicate signal)
                base[5],                        # same DOB
                maybe_null(base[6]),
                maybe_null(base[7]),
            ))
            continue

        rows.append((
            i,
            first,
            last,
            maybe_null(fake.email()),
            maybe_null(fake.phone_number()[:20]),
            maybe_null(dob),
            maybe_null(dirty_text(fake.city())),
            maybe_null(random.choice(indian_states)),
        ))
    return rows


def generate_accounts(n: int, customer_ids: list[int]) -> list[tuple]:
    """
    Returns list of tuples matching columns:
    (account_id, customer_id, account_type, account_status, balance, opened_date)
    """
    account_types   = ["Savings", "Current", "Salary", "Fixed Deposit", "Recurring Deposit"]
    account_statuses = ["Active", "Inactive", "Closed", "Suspended", "ACTIVE", "active"]  # dirty casing

    rows = []
    for i in range(1, n + 1):
        cid    = random.choice(customer_ids)
        atype  = dirty_text(random.choice(account_types))
        status = random.choice(account_statuses)

        # Unusual balances: negative or extremely high
        r = random.random()
        if r < 0.02:
            balance = round(random.uniform(-5000, -1), 2)       # negative balance (dirty)
        elif r < 0.02 + OUTLIER_RATE:
            balance = round(random.uniform(5_000_000, 50_000_000), 2)  # outlier high
        else:
            balance = maybe_null(round(random.uniform(100, 500_000), 2))

        opened = rand_date(date(2010, 1, 1), date(2024, 12, 31))
        rows.append((i, cid, atype, status, balance, maybe_null(opened)))
    return rows


def generate_transactions(n: int, account_ids: list[int]) -> list[tuple]:
    """
    Returns list of tuples matching columns:
    (transaction_id, account_id, transaction_type, amount,
     transaction_status, transaction_date, merchant_name, description)
    """
    tx_types    = ["Debit", "Credit", "DEBIT", "credit", "Transfer", "Refund"]  # dirty casing
    tx_statuses = ["Success", "Failed", "Pending", "Reversed", "SUCCESS"]
    merchants   = [
        "Amazon", "Flipkart", "Swiggy", "Zomato", "BigBasket", "Myntra",
        "IRCTC", "BookMyShow", "Paytm", "PhonePe", "Uber", "Ola",
        "Netflix", "Hotstar", "Jio", "Airtel", None,  # None = no merchant (dirty)
    ]
    descriptions = [
        "Online purchase", "ATM withdrawal", "UPI transfer", "Bill payment",
        "Salary credit", "EMI debit", "Refund", "Interest credit",
        "  Online purchase  ",   # extra whitespace (dirty)
        "ONLINE PURCHASE",       # all caps (dirty)
        None,                    # NULL description (dirty)
    ]

    rows = []
    for i in range(1, n + 1):
        aid    = random.choice(account_ids)
        ttype  = random.choice(tx_types)
        status = random.choice(tx_statuses)
        tx_dt  = fake.date_time_between(start_date="-5y", end_date="now")

        # Outlier amounts
        r = random.random()
        if r < OUTLIER_RATE:
            amount = round(random.uniform(500_000, 10_000_000), 2)
        elif r < OUTLIER_RATE * 2:
            amount = round(random.uniform(0.01, 1.00), 2)   # suspiciously small
        else:
            amount = round(random.uniform(10, 100_000), 2)

        merchant = maybe_null(random.choice(merchants))
        desc     = maybe_null(random.choice(descriptions))

        rows.append((i, aid, ttype, amount, status, tx_dt, merchant, desc))
    return rows

# ── Inserters ─────────────────────────────────────────────────────────────────
def insert_customers(cursor, rows: list[tuple]):
    sql = """
        INSERT INTO customers
            (customer_id, first_name, last_name, email, phone,
             date_of_birth, city, state)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    cursor.executemany(sql, rows)
    log.info("Inserted %d customers", len(rows))


def insert_accounts(cursor, rows: list[tuple]):
    sql = """
        INSERT INTO accounts
            (account_id, customer_id, account_type, account_status,
             balance, opened_date)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    cursor.executemany(sql, rows)
    log.info("Inserted %d accounts", len(rows))


def insert_transactions(cursor, rows: list[tuple]):
    sql = """
        INSERT INTO transactions
            (transaction_id, account_id, transaction_type, amount,
             transaction_status, transaction_date, merchant_name, description)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    cursor.executemany(sql, rows)
    log.info("Inserted %d transactions", len(rows))

# ── Verification ──────────────────────────────────────────────────────────────
def run_verification(cursor):
    checks = {
        "Total customers":                  "SELECT COUNT(*) FROM customers",
        "Total accounts":                   "SELECT COUNT(*) FROM accounts",
        "Total transactions":               "SELECT COUNT(*) FROM transactions",
        "Accounts with invalid customer":   """
            SELECT COUNT(*) FROM accounts a
            LEFT JOIN customers c ON a.customer_id = c.customer_id
            WHERE c.customer_id IS NULL
        """,
        "Transactions with invalid account": """
            SELECT COUNT(*) FROM transactions t
            LEFT JOIN accounts a ON t.account_id = a.account_id
            WHERE a.account_id IS NULL
        """,
        "Customers with NULL email":        "SELECT COUNT(*) FROM customers WHERE email IS NULL",
        "Customers with NULL phone":        "SELECT COUNT(*) FROM customers WHERE phone IS NULL",
        "Accounts with NULL balance":       "SELECT COUNT(*) FROM accounts WHERE balance IS NULL",
        "Transactions with NULL merchant":  "SELECT COUNT(*) FROM transactions WHERE merchant_name IS NULL",
        "Transactions with NULL desc":      "SELECT COUNT(*) FROM transactions WHERE description IS NULL",
        "Negative account balances":        "SELECT COUNT(*) FROM accounts WHERE balance < 0",
        "Outlier transactions (>500k)":     "SELECT COUNT(*) FROM transactions WHERE amount > 500000",
    }
    log.info("\n%s", "─" * 55)
    log.info("VERIFICATION RESULTS")
    log.info("─" * 55)
    for label, query in checks.items():
        cursor.execute(query)
        count = cursor.fetchone()[0]
        log.info("  %-42s %d", label + ":", count)
    log.info("─" * 55)

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    log.info("Connecting to RDS MySQL …")
    conn = get_connection()
    cursor = conn.cursor()
    log.info("Connected ✅")

    try:
        # ── Customers ──
        log.info("Generating %d customers …", NUM_CUSTOMERS)
        customers = generate_customers(NUM_CUSTOMERS)
        customer_ids = [row[0] for row in customers]

        log.info("Inserting customers …")
        insert_customers(cursor, customers)
        conn.commit()

        # ── Accounts ──
        log.info("Generating %d accounts …", NUM_ACCOUNTS)
        accounts = generate_accounts(NUM_ACCOUNTS, customer_ids)
        account_ids = [row[0] for row in accounts]

        log.info("Inserting accounts …")
        insert_accounts(cursor, accounts)
        conn.commit()

        # ── Transactions ──
        log.info("Generating %d transactions …", NUM_TRANSACTIONS)
        transactions = generate_transactions(NUM_TRANSACTIONS, account_ids)

        log.info("Inserting transactions …")
        insert_transactions(cursor, transactions)
        conn.commit()

        # ── Verify ──
        run_verification(cursor)

    except mysql.connector.Error as exc:
        conn.rollback()
        log.error("MySQL error — rolled back. Details: %s", exc)
        raise
    except Exception as exc:
        conn.rollback()
        log.error("Unexpected error — rolled back. Details: %s", exc)
        raise
    finally:
        cursor.close()
        conn.close()
        log.info("Connection closed.")


if __name__ == "__main__":
    main()
