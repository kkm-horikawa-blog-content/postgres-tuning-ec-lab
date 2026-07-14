#!/usr/bin/env python3
import argparse
import sys
import random
import json
from datetime import datetime, timedelta
from typing import Generator, Tuple, Any, Optional
import psycopg
from psycopg.types.json import Jsonb
from faker import Faker

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="EC tuning database loader")
    parser.add_argument("--dsn", required=True, help="Database connection string")
    parser.add_argument("--scale", type=int, default=1000000, help="Scale factor")
    parser.add_argument("--tables", nargs="*", help="Tables to load (default: all)")
    return parser.parse_args()

def log_progress(message: str) -> None:
    print(message, file=sys.stderr)

class SeedPool:
    def __init__(self, faker_instance: Faker, scale: int):
        self.faker = faker_instance
        self.scale = scale
        
        self.first_names = [faker_instance.first_name() for _ in range(5000)]
        self.last_names = [faker_instance.last_name() for _ in range(5000)]
        self.prefectures = [
            "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
            "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
            "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "愛知県",
            "三重県", "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県",
            "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県", "香川県",
            "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県", "熊本県", "大分県",
            "宮崎県", "鹿児島県", "沖縄県"
        ]
        self.product_names = [faker_instance.word() + " " + faker_instance.word() for _ in range(3000)]
        
        self.review_patterns = [
            "壊れやすい商品で困った",
            "梱包が丁寧で満足",
            "対応が悪く不満",
            "品質は良いが高い",
            "すぐに壊れた",
            "梱包に損傷があった",
            "カスタマー対応が迅速",
            "商品説明と異なる",
            "梱包が雑だった",
            "壊れないし長持ちする"
        ]

def build_scale_factors(scale: int) -> dict:
    """Calculate table row counts based on scale factor"""
    return {
        "customers": max(int(scale * 300000 / 1000000), 100),
        "addresses": max(int(scale * 400000 / 1000000), 100),
        "product_categories": 10,
        "products": max(int(scale * 50000 / 1000000), 10),
        "product_images": max(int(scale * 150000 / 1000000), 50),
        "tags": 500,
        "product_tags": max(int(scale * 80000 / 1000000), 100),
        "warehouses": 15,
        "inventories": max(int(scale * 100000 / 1000000), 50),
        "carts": max(int(scale * 300000 / 1000000), 100),
        "cart_items": max(int(scale * 600000 / 1000000), 200),
        "coupons": 100,
        "orders": max(int(scale * 5000000 / 1000000), 1000),
        "order_items": max(int(scale * 15000000 / 1000000), 5000),
        "order_coupons": max(int(scale * 500000 / 1000000), 500),
        "payments": max(int(scale * 5000000 / 1000000), 1000),
        "shipments": max(int(scale * 5000000 / 1000000), 1000),
        "reviews": max(int(scale * 2000000 / 1000000), 2000),
        "review_comments": max(int(scale * 3000000 / 1000000), 3000),
        "access_logs": max(int(scale * 20000000 / 1000000), 10000),
    }

def copy_rows(
    conn: psycopg.Connection,
    table: str,
    columns: list[str],
    rows: Generator[Tuple[Any, ...], None, None]
) -> int:
    """Stream rows into table using psycopg3 COPY"""
    row_count = 0
    cols_str = ", ".join(columns)
    with conn.cursor().copy(f"COPY {table} ({cols_str}) FROM STDIN") as cp:
        for row in rows:
            cp.write_row(row)
            row_count += 1
            if row_count % 1000000 == 0:
                log_progress(f"  {row_count:,} rows")
    return row_count

def load_customers(conn: psycopg.Connection, pool: SeedPool, count: int) -> None:
    log_progress(f"Loading {count:,} customers...")
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    
    def row_generator() -> Generator[Tuple[str, str, str, str, datetime], None, None]:
        for i in range(count):
            first = random.choice(pool.first_names)
            last = random.choice(pool.last_names)
            name = f"{last} {first}"
            email = f"user{i:08d}@example.com"
            prefecture = random.choice(pool.prefectures)
            segment = random.choice(["bronze", "silver", "gold", "platinum"])
            created = base_time + timedelta(days=random.randint(0, 730))
            yield (name, email, prefecture, segment, created)
    
    copy_rows(conn, "customers", ["name", "email", "prefecture", "segment", "created_at"], row_generator())
    conn.commit()

def load_addresses(conn: psycopg.Connection, pool: SeedPool, customer_count: int) -> None:
    log_progress(f"Loading ~{int(customer_count * 1.33):,} addresses...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
    
    def row_generator() -> Generator[Tuple[int, str, str, str, str, bool], None, None]:
        for customer_id in customer_ids:
            addr_count = random.randint(1, 3)
            for _ in range(addr_count):
                postal = f"{random.randint(100, 999):03d}{random.randint(0, 9999):04d}"
                prefecture = random.choice(pool.prefectures)
                city = random.choice(pool.prefectures)
                address_line = f"{random.randint(1, 100)}-{random.randint(1, 100)}-{random.randint(1, 100)}"
                is_default = random.choice([True, False])
                yield (customer_id, postal, prefecture, city, address_line, is_default)
    
    copy_rows(conn, "addresses", ["customer_id", "postal_code", "prefecture", "city", "address_line", "is_default"], row_generator())
    conn.commit()

def load_categories(conn: psycopg.Connection, pool: SeedPool) -> None:
    log_progress("Loading product categories...")
    
    def row_generator() -> Generator[Tuple[Optional[int], str], None, None]:
        for i in range(5):
            name = f"カテゴリ{i+1}"
            yield (None, name)
        
        for parent_id in range(1, 6):
            for i in range(8):
                name = f"カテゴリ{parent_id}-{i+1}"
                yield (parent_id, name)
    
    copy_rows(conn, "product_categories", ["parent_id", "name"], row_generator())
    conn.commit()

def load_products(conn: psycopg.Connection, pool: SeedPool, count: int) -> None:
    log_progress(f"Loading {count:,} products...")
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    
    def row_generator() -> Generator[Tuple[int, str, int, Jsonb, str, datetime], None, None]:
        for _ in range(count):
            category_id = random.randint(6, 40)
            name = random.choice(pool.product_names)
            price = random.randint(100, 100000)
            colors = ["赤", "青", "緑", "黒", "白", "黄"]
            sizes = ["S", "M", "L", "XL"]
            materials = ["綿", "ポリエステル", "ウール", "シルク"]
            attributes = {
                "color": random.choice(colors),
                "size": random.choice(sizes),
                "material": random.choice(materials)
            }
            description = f"高品質な{name}です。"
            created = base_time + timedelta(days=random.randint(0, 730))
            yield (category_id, name, price, Jsonb(attributes), description, created)
    
    copy_rows(conn, "products", ["category_id", "name", "price", "attributes", "description", "created_at"], row_generator())
    conn.commit()

def load_product_images(conn: psycopg.Connection, product_count: int) -> None:
    log_progress(f"Loading ~{int(product_count * 3):,} product images...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
    
    base_time = datetime.now(datetime.now().astimezone().tzinfo)
    
    def row_generator() -> Generator[Tuple[int, str, int, datetime], None, None]:
        for product_id in product_ids:
            img_count = random.randint(2, 5)
            for pos in range(img_count):
                url = f"https://example.com/products/{product_id}/image_{pos}.jpg"
                created = base_time - timedelta(days=random.randint(0, 730))
                yield (product_id, url, pos, created)
    
    copy_rows(conn, "product_images", ["product_id", "url", "position", "created_at"], row_generator())
    conn.commit()

def load_tags(conn: psycopg.Connection) -> None:
    log_progress("Loading 500 tags...")
    
    def row_generator() -> Generator[Tuple[str], None, None]:
        for i in range(500):
            tag = f"tag_{i:04d}"
            yield (tag,)
    
    copy_rows(conn, "tags", ["name"], row_generator())
    conn.commit()

def load_product_tags(conn: psycopg.Connection, product_count: int) -> None:
    log_progress("Loading product tags...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM tags ORDER BY id")
        tag_ids = [row[0] for row in cur.fetchall()]
    
    def row_generator() -> Generator[Tuple[int, int], None, None]:
        for product_id in product_ids:
            tag_count = random.randint(1, 4)
            selected_tags = random.sample(tag_ids, min(tag_count, len(tag_ids)))
            for tag_id in selected_tags:
                yield (product_id, tag_id)
    
    copy_rows(conn, "product_tags", ["product_id", "tag_id"], row_generator())
    conn.commit()

def load_warehouses(conn: psycopg.Connection, pool: SeedPool) -> None:
    log_progress("Loading warehouses...")
    
    def row_generator() -> Generator[Tuple[str, str], None, None]:
        for i in range(15):
            name = f"倉庫_{i+1}"
            prefecture = random.choice(pool.prefectures)
            yield (name, prefecture)
    
    copy_rows(conn, "warehouses", ["name", "prefecture"], row_generator())
    conn.commit()

def load_inventories(conn: psycopg.Connection, product_count: int) -> None:
    log_progress("Loading inventories...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id LIMIT 50")
        hot_products = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id OFFSET 50")
        regular_products = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM warehouses ORDER BY id")
        warehouse_ids = [row[0] for row in cur.fetchall()]
    
    def row_generator() -> Generator[Tuple[int, int, int], None, None]:
        for product_id in hot_products:
            warehouse_id = random.choice(warehouse_ids)
            stock = random.randint(5, 50)
            yield (product_id, warehouse_id, stock)
        
        for product_id in regular_products[:5000]:
            wh_count = random.randint(1, 5)
            for _ in range(wh_count):
                warehouse_id = random.choice(warehouse_ids)
                stock = random.randint(100, 1000)
                yield (product_id, warehouse_id, stock)
    
    copy_rows(conn, "inventories", ["product_id", "warehouse_id", "stock"], row_generator())
    conn.commit()

def load_carts(conn: psycopg.Connection, customer_count: int) -> None:
    log_progress(f"Loading ~{customer_count:,} carts...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
    
    base_time = datetime.now(datetime.now().astimezone().tzinfo)
    
    def row_generator() -> Generator[Tuple[int, datetime], None, None]:
        for customer_id in customer_ids:
            created = base_time - timedelta(days=random.randint(0, 30))
            yield (customer_id, created)
    
    copy_rows(conn, "carts", ["customer_id", "created_at"], row_generator())
    conn.commit()

def load_cart_items(conn: psycopg.Connection) -> None:
    log_progress("Loading cart items...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM carts ORDER BY id")
        cart_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
    
    def row_generator() -> Generator[Tuple[int, int, int], None, None]:
        for cart_id in cart_ids:
            item_count = random.randint(1, 5)
            for _ in range(item_count):
                product_id = random.choice(product_ids)
                quantity = random.randint(1, 10)
                yield (cart_id, product_id, quantity)
    
    copy_rows(conn, "cart_items", ["cart_id", "product_id", "quantity"], row_generator())
    conn.commit()

def load_coupons(conn: psycopg.Connection) -> None:
    log_progress("Loading coupons...")
    
    def row_generator() -> Generator[Tuple[str, int, datetime], None, None]:
        created_base = datetime.now(datetime.now().astimezone().tzinfo)
        for i in range(100):
            code = f"COUPON{i+1:05d}"
            discount = random.randint(5, 50)
            created = created_base - timedelta(days=random.randint(1, 365))
            yield (code, discount, created)
    
    copy_rows(conn, "coupons", ["code", "discount_rate", "created_at"], row_generator())
    conn.commit()

def load_orders(conn: psycopg.Connection, order_count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {order_count:,} orders...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id, prefecture FROM customers ORDER BY id")
        customer_prefs = {row[0]: row[1] for row in cur.fetchall()}
        customer_ids = list(customer_prefs.keys())
    
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    
    def row_generator() -> Generator[Tuple[int, str, datetime, int, str], None, None]:
        for _ in range(order_count):
            customer_id = random.choice(customer_ids)
            rand_status = random.random()
            if rand_status < 0.90:
                status = "completed"
            elif rand_status < 0.95:
                status = "pending"
            elif rand_status < 0.99:
                status = "refunded"
            else:
                status = "cancelled"
            
            ordered = base_time + timedelta(days=random.randint(0, 730))
            
            if random.random() < 0.80:
                shipping_prefecture = customer_prefs[customer_id]
            else:
                shipping_prefecture = random.choice(pool.prefectures)
            
            total_amount = random.randint(1000, 100000)
            yield (customer_id, status, ordered, total_amount, shipping_prefecture)
    
    copy_rows(conn, "orders", ["customer_id", "status", "ordered_at", "total_amount", "shipping_prefecture"], row_generator())
    conn.commit()

def load_order_items(conn: psycopg.Connection, order_count: int) -> None:
    log_progress("Loading order items...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM orders ORDER BY id")
        order_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
    
    def row_generator() -> Generator[Tuple[int, int, int, int], None, None]:
        for order_id in order_ids:
            item_count = random.randint(1, 5)
            for _ in range(item_count):
                product_id = random.choice(product_ids)
                quantity = random.randint(1, 10)
                unit_price = random.randint(100, 50000)
                yield (order_id, product_id, quantity, unit_price)
    
    copy_rows(conn, "order_items", ["order_id", "product_id", "quantity", "unit_price"], row_generator())
    conn.commit()

def load_order_coupons(conn: psycopg.Connection, order_count: int) -> None:
    log_progress("Loading order coupons...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM orders ORDER BY id")
        order_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT code FROM coupons ORDER BY id")
        coupon_codes = [row[0] for row in cur.fetchall()]
    
    applied = datetime.now(datetime.now().astimezone().tzinfo)
    
    def row_generator() -> Generator[Tuple[int, str, datetime], None, None]:
        for order_id in order_ids:
            if random.random() < 0.10:
                coupon_code = random.choice(coupon_codes)
                yield (order_id, coupon_code, applied)
    
    copy_rows(conn, "order_coupons", ["order_id", "coupon_code", "applied_at"], row_generator())
    conn.commit()

def load_payments(conn: psycopg.Connection) -> None:
    log_progress("Loading payments...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM orders ORDER BY id")
        order_ids = [row[0] for row in cur.fetchall()]
    
    methods = ["credit_card", "bank_transfer", "convenience_store", "digital_wallet"]
    
    def row_generator() -> Generator[Tuple[int, str, int, datetime], None, None]:
        for order_id in order_ids:
            method = random.choice(methods)
            amount = random.randint(1000, 100000)
            paid = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=random.randint(0, 730))
            yield (order_id, method, amount, paid)
    
    copy_rows(conn, "payments", ["order_id", "method", "amount", "paid_at"], row_generator())
    conn.commit()

def load_shipments(conn: psycopg.Connection) -> None:
    log_progress("Loading shipments...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id, ordered_at FROM orders ORDER BY id")
        orders = cur.fetchall()
    
    carriers = ["Yamato", "Sagawa", "Japan Post", "Amazon Logistics"]
    
    def row_generator() -> Generator[Tuple[int, str, datetime, datetime], None, None]:
        for order_id, ordered_at in orders:
            carrier = random.choice(carriers)
            shipped = ordered_at + timedelta(days=random.randint(1, 7))
            delivered = shipped + timedelta(days=random.randint(1, 14))
            yield (order_id, carrier, shipped, delivered)
    
    copy_rows(conn, "shipments", ["order_id", "carrier", "shipped_at", "delivered_at"], row_generator())
    conn.commit()

def load_reviews(conn: psycopg.Connection, count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {count:,} reviews...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
    
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    
    def row_generator() -> Generator[Tuple[int, int, int, str, datetime], None, None]:
        for _ in range(count):
            product_id = random.choice(product_ids)
            customer_id = random.choice(customer_ids)
            rating = random.randint(1, 5)
            body = random.choice(pool.review_patterns)
            created = base_time + timedelta(days=random.randint(0, 730))
            yield (product_id, customer_id, rating, body, created)
    
    copy_rows(conn, "reviews", ["product_id", "customer_id", "rating", "body", "created_at"], row_generator())
    conn.commit()

def load_review_comments(conn: psycopg.Connection, count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {count:,} review comments...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM reviews ORDER BY id")
        review_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
    
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    
    def row_generator() -> Generator[Tuple[int, int, str, datetime], None, None]:
        for review_id in review_ids:
            comment_count = random.randint(0, 3)
            for _ in range(comment_count):
                customer_id = random.choice(customer_ids)
                body = random.choice(pool.review_patterns)
                created = base_time + timedelta(days=random.randint(0, 730))
                yield (review_id, customer_id, body, created)
    
    copy_rows(conn, "review_comments", ["review_id", "customer_id", "body", "created_at"], row_generator())
    conn.commit()

def load_access_logs(conn: psycopg.Connection, count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {count:,} access logs...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
    
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    devices = ["mobile", "desktop", "tablet"]
    paths = ["/", "/products", "/orders", "/cart", "/account"]
    
    def row_generator() -> Generator[Tuple[Optional[int], Optional[int], datetime, str, str, Jsonb], None, None]:
        for _ in range(count):
            customer_id = random.choice(customer_ids) if random.random() < 0.7 else None
            product_id = random.choice(product_ids) if random.random() < 0.5 else None
            occurred = base_time + timedelta(days=random.randint(0, 730), seconds=random.randint(0, 86400))
            path = random.choice(paths)
            user_agent = f"Mozilla {random.randint(1, 100)}"
            metadata = Jsonb({
                "device": random.choice(devices),
                "referrer": random.choice(["google", "direct", "social"])
            })
            yield (customer_id, product_id, occurred, path, user_agent, metadata)
    
    copy_rows(conn, "access_logs", ["customer_id", "product_id", "occurred_at", "path", "user_agent", "metadata"], row_generator())
    conn.commit()

def main() -> None:
    args = parse_args()
    random.seed(42)
    
    log_progress(f"Connecting to {args.dsn}...")
    conn = psycopg.connect(args.dsn)
    
    faker = Faker("ja_JP")
    pool = SeedPool(faker, args.scale)
    scales = build_scale_factors(args.scale)
    
    tables = args.tables if args.tables else list(scales.keys())
    
    log_progress(f"Scale factors: {args.scale}")
    log_progress(f"Loading tables: {', '.join(tables)}")
    
    try:
        if "customers" in tables:
            load_customers(conn, pool, scales["customers"])
        if "addresses" in tables:
            load_addresses(conn, pool, scales["customers"])
        if "product_categories" in tables:
            load_categories(conn, pool)
        if "products" in tables:
            load_products(conn, pool, scales["products"])
        if "product_images" in tables:
            load_product_images(conn, scales["products"])
        if "tags" in tables:
            load_tags(conn)
        if "product_tags" in tables:
            load_product_tags(conn, scales["products"])
        if "warehouses" in tables:
            load_warehouses(conn, pool)
        if "inventories" in tables:
            load_inventories(conn, scales["products"])
        if "carts" in tables:
            load_carts(conn, scales["customers"])
        if "cart_items" in tables:
            load_cart_items(conn)
        if "coupons" in tables:
            load_coupons(conn)
        if "orders" in tables:
            load_orders(conn, scales["orders"], pool)
        if "order_items" in tables:
            load_order_items(conn, scales["orders"])
        if "order_coupons" in tables:
            load_order_coupons(conn, scales["orders"])
        if "payments" in tables:
            load_payments(conn)
        if "shipments" in tables:
            load_shipments(conn)
        if "reviews" in tables:
            load_reviews(conn, scales["reviews"], pool)
        if "review_comments" in tables:
            load_review_comments(conn, scales["review_comments"], pool)
        if "access_logs" in tables:
            load_access_logs(conn, scales["access_logs"], pool)
        
        log_progress("All tables loaded successfully")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
