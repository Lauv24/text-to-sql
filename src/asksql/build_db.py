"""Build data/olist.duckdb from the raw Olist CSV files. Every change made to the raw data is listed in CHANGES."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "olist.duckdb"

CHANGES = [
    "Short table names, and the misspelt 'lenght' columns renamed to 'length'.",
    "Money stored as exact decimals instead of floating point.",
    "Added English names for 2 categories missing from the translation file (13 products).",
    "geolocation reduced from about 1 million points to one median point per zip prefix; 42 points outside Brazil dropped.",
    "Two seller_city values that are not cities (a number and an email address) set to NULL.",
]

TABLES = {
    "category_names": ("product_category_name_translation", """
        product_category_name VARCHAR PRIMARY KEY, product_category_name_english VARCHAR NOT NULL""",
        "product_category_name, product_category_name_english"),
    "customers": ("olist_customers_dataset", """
        customer_id VARCHAR PRIMARY KEY, customer_unique_id VARCHAR NOT NULL, customer_zip_code_prefix VARCHAR,
        customer_city VARCHAR, customer_state VARCHAR""",
        "customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state"),
    "sellers": ("olist_sellers_dataset", """
        seller_id VARCHAR PRIMARY KEY, seller_zip_code_prefix VARCHAR, seller_city VARCHAR, seller_state VARCHAR""",
        """seller_id, seller_zip_code_prefix,
        CASE WHEN regexp_matches(seller_city, '^[0-9]+$|@') THEN NULL ELSE seller_city END, seller_state"""),
    "products": ("olist_products_dataset", """
        product_id VARCHAR PRIMARY KEY, product_category_name VARCHAR, product_name_length INTEGER,
        product_description_length INTEGER, product_photos_qty INTEGER, product_weight_g INTEGER,
        product_length_cm INTEGER, product_height_cm INTEGER, product_width_cm INTEGER""",
        """product_id, product_category_name, product_name_lenght, product_description_lenght, product_photos_qty,
        product_weight_g, product_length_cm, product_height_cm, product_width_cm"""),
    "orders": ("olist_orders_dataset", """
        order_id VARCHAR PRIMARY KEY, customer_id VARCHAR NOT NULL REFERENCES customers(customer_id),
        order_status VARCHAR NOT NULL, order_purchase_timestamp TIMESTAMP NOT NULL, order_approved_at TIMESTAMP,
        order_delivered_carrier_date TIMESTAMP, order_delivered_customer_date TIMESTAMP,
        order_estimated_delivery_date TIMESTAMP NOT NULL""",
        """order_id, customer_id, order_status, order_purchase_timestamp, order_approved_at,
        order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date"""),
    "order_items": ("olist_order_items_dataset", """
        order_id VARCHAR REFERENCES orders(order_id), order_item_id INTEGER,
        product_id VARCHAR NOT NULL REFERENCES products(product_id),
        seller_id VARCHAR NOT NULL REFERENCES sellers(seller_id), shipping_limit_date TIMESTAMP,
        price DECIMAL(10,2) NOT NULL, freight_value DECIMAL(10,2) NOT NULL, PRIMARY KEY (order_id, order_item_id)""",
        "order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value"),
    "payments": ("olist_order_payments_dataset", """
        order_id VARCHAR REFERENCES orders(order_id), payment_sequential INTEGER, payment_type VARCHAR NOT NULL,
        payment_installments INTEGER NOT NULL, payment_value DECIMAL(10,2) NOT NULL,
        PRIMARY KEY (order_id, payment_sequential)""",
        "order_id, payment_sequential, payment_type, payment_installments, payment_value"),
    "reviews": ("olist_order_reviews_dataset", """
        review_id VARCHAR, order_id VARCHAR REFERENCES orders(order_id), review_score INTEGER NOT NULL,
        review_comment_title VARCHAR, review_comment_message VARCHAR, review_creation_date TIMESTAMP,
        review_answer_timestamp TIMESTAMP, PRIMARY KEY (review_id, order_id)""",
        """review_id, order_id, review_score, review_comment_title, review_comment_message, review_creation_date,
        review_answer_timestamp"""),
}


def build(raw: Path = RAW, db: Path = DB) -> Path:
    tmp = db.with_suffix(".building.duckdb")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))

    def csv(name: str) -> str:
        return f"read_csv('{(raw / name).as_posix()}.csv', header=true, quote='\"', escape='\"', sample_size=-1)"

    for table, (source, columns, select) in TABLES.items():
        con.execute(f"CREATE TABLE {table} ({columns})")
        con.execute(f"INSERT INTO {table} SELECT {select} FROM {csv(source)}")
    con.execute("""INSERT INTO category_names VALUES
        ('pc_gamer', 'pc_gamer'), ('portateis_cozinha_e_preparadores_de_alimentos', 'portable_kitchen_food_processors')""")
    con.execute(f"""CREATE TABLE geolocation AS
        SELECT geolocation_zip_code_prefix AS zip_code_prefix, median(geolocation_lat) AS latitude,
               median(geolocation_lng) AS longitude
        FROM {csv('olist_geolocation_dataset')}
        WHERE geolocation_lat BETWEEN -34 AND 5.5 AND geolocation_lng BETWEEN -74 AND -34
        GROUP BY 1 ORDER BY 1""")
    con.close()
    tmp.replace(db)
    return db


if __name__ == "__main__":
    path = build()
    con = duckdb.connect(str(path), read_only=True)
    for (name,) in con.execute("SELECT table_name FROM duckdb_tables() ORDER BY 1").fetchall():
        print(f"{name:16}{con.execute(f'SELECT count(*) FROM {name}').fetchone()[0]:>9,}")
    print(f"{path.name}: {path.stat().st_size / 1e6:.0f} MB")
