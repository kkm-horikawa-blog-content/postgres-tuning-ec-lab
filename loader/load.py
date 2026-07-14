#!/usr/bin/env python3
import argparse
import sys
import random
from datetime import datetime, timedelta
from io import StringIO
import psycopg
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
        
        # Generate seed pools (one-time generation)
        self.first_names = [faker_instance.first_name() for _ in range(5000)]
        self.last_names = [faker_instance.last_name() for _ in range(5000)]
        self.emails = [faker_instance.email() for _ in range(10000)]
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
        self.category_names = [faker_instance.word() for _ in range(200)]
        self.tag_names = [faker_instance.word() for _ in range(500)]
        self.warehouse_names = [faker_instance.city() for _ in range(20)]
        
        # Review comment text patterns (including keywords for search testing)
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

def load_customers(conn: psycopg.Connection, pool: SeedPool, count: int) -> None:
    log_progress(f"Loading {count:,} customers...")
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    
    with conn.cursor() as cur:
        buffer = StringIO()
        for i in range(count):
            first = random.choice(pool.first_names)
            last = random.choice(pool.last_names)
            name = f"{last} {first}"
            email = random.choice(pool.emails)
            prefecture = random.choice(pool.prefectures)
            segment = random.choice(["bronze", "silver", "gold", "platinum"])
            created = base_time + timedelta(days=random.randint(0, 730))
            
            buffer.write(f"{name}\t{email}\t{prefecture}\t{segment}\t{created.isoformat()}\n")
            
            if (i + 1) % 1000000 == 0:
                log_progress(f"  {i + 1:,} rows ({i + 1 / (i + 1):.1f} rows/s)")
        
        buffer.seek(0)
        cur.copy_from(buffer, "customers", columns=["name", "email", "prefecture", "segment", "created_at"])
        conn.commit()

def load_addresses(conn: psycopg.Connection, pool: SeedPool, customer_count: int) -> None:
    log_progress(f"Loading ~{int(customer_count * 1.33):,} addresses...")
    
    with conn.cursor() as cur:
        # Get customer IDs
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        for customer_id in customer_ids:
            # 1-3 addresses per customer
            addr_count = random.randint(1, 3)
            for _ in range(addr_count):
                postal = f"{random.randint(100, 999):03d}{random.randint(0, 9999):04d}"
                prefecture = random.choice(pool.prefectures)
                city = random.choice(pool.prefectures)
                address_line = f"{random.randint(1, 100)}-{random.randint(1, 100)}-{random.randint(1, 100)}"
                is_default = random.choice([True, False])
                
                buffer.write(f"{customer_id}\t{postal}\t{prefecture}\t{city}\t{address_line}\t{is_default}\n")
                row_count += 1
                
                if row_count % 1000000 == 0:
                    log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "addresses", columns=["customer_id", "postal_code", "prefecture", "city", "address_line", "is_default"])
        conn.commit()

def load_categories(conn: psycopg.Connection, pool: SeedPool) -> None:
    log_progress("Loading product categories...")
    
    with conn.cursor() as cur:
        buffer = StringIO()
        # Parent categories
        for i in range(5):
            name = f"カテゴリ{i+1}"
            buffer.write(f"\\N\t{name}\n")
        
        # Child categories
        for parent_id in range(1, 6):
            for i in range(8):
                name = f"カテゴリ{parent_id}-{i+1}"
                buffer.write(f"{parent_id}\t{name}\n")
        
        buffer.seek(0)
        cur.copy_from(buffer, "product_categories", columns=["parent_id", "name"])
        conn.commit()

def load_products(conn: psycopg.Connection, pool: SeedPool, count: int) -> None:
    log_progress(f"Loading {count:,} products...")
    base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
    
    with conn.cursor() as cur:
        buffer = StringIO()
        for i in range(count):
            category_id = random.randint(6, 40)  # Child categories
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
            
            buffer.write(f"{category_id}\t{name}\t{price}\t{str(attributes).replace(chr(39), '\"')}\t{description}\t{created.isoformat()}\n")
            
            if (i + 1) % 1000000 == 0:
                log_progress(f"  {i + 1:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "products", columns=["category_id", "name", "price", "attributes", "description", "created_at"])
        conn.commit()

def load_product_images(conn: psycopg.Connection, product_count: int) -> None:
    log_progress(f"Loading ~{int(product_count * 3):,} product images...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        base_time = datetime.now(datetime.now().astimezone().tzinfo)
        for product_id in product_ids:
            # 2-5 images per product
            img_count = random.randint(2, 5)
            for pos in range(img_count):
                url = f"https://example.com/products/{product_id}/image_{pos}.jpg"
                created = base_time - timedelta(days=random.randint(0, 730))
                
                buffer.write(f"{product_id}\t{url}\t{pos}\t{created.isoformat()}\n")
                row_count += 1
                
                if row_count % 1000000 == 0:
                    log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "product_images", columns=["product_id", "url", "position", "created_at"])
        conn.commit()

def load_tags(conn: psycopg.Connection, pool: SeedPool) -> None:
    log_progress(f"Loading {len(pool.tag_names)} tags...")
    
    with conn.cursor() as cur:
        buffer = StringIO()
        for tag in pool.tag_names:
            buffer.write(f"{tag}\n")
        
        buffer.seek(0)
        cur.copy_from(buffer, "tags", columns=["name"])
        conn.commit()

def load_product_tags(conn: psycopg.Connection, product_count: int) -> None:
    log_progress(f"Loading product tags...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM tags ORDER BY id")
        tag_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        for product_id in product_ids:
            # 1-4 tags per product
            tag_count = random.randint(1, 4)
            selected_tags = random.sample(tag_ids, min(tag_count, len(tag_ids)))
            for tag_id in selected_tags:
                buffer.write(f"{product_id}\t{tag_id}\n")
                row_count += 1
                
                if row_count % 1000000 == 0:
                    log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "product_tags", columns=["product_id", "tag_id"])
        conn.commit()

def load_warehouses(conn: psycopg.Connection, pool: SeedPool) -> None:
    log_progress("Loading warehouses...")
    
    with conn.cursor() as cur:
        buffer = StringIO()
        for i in range(15):
            name = f"倉庫_{i+1}"
            prefecture = random.choice(pool.prefectures)
            buffer.write(f"{name}\t{prefecture}\n")
        
        buffer.seek(0)
        cur.copy_from(buffer, "warehouses", columns=["name", "prefecture"])
        conn.commit()

def load_inventories(conn: psycopg.Connection, product_count: int) -> None:
    log_progress(f"Loading inventories...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id LIMIT 50")
        hot_products = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id OFFSET 50")
        regular_products = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM warehouses ORDER BY id")
        warehouse_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        
        # Hot products: single warehouse, low stock
        for product_id in hot_products:
            warehouse_id = random.choice(warehouse_ids)
            stock = random.randint(5, 50)
            buffer.write(f"{product_id}\t{warehouse_id}\t{stock}\n")
            row_count += 1
        
        # Regular products: distributed across warehouses
        for product_id in regular_products[:5000]:
            wh_count = random.randint(1, 5)
            for _ in range(wh_count):
                warehouse_id = random.choice(warehouse_ids)
                stock = random.randint(100, 1000)
                buffer.write(f"{product_id}\t{warehouse_id}\t{stock}\n")
                row_count += 1
                
                if row_count % 1000000 == 0:
                    log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "inventories", columns=["product_id", "warehouse_id", "stock"])
        conn.commit()

def load_carts(conn: psycopg.Connection, customer_count: int) -> None:
    log_progress(f"Loading ~{customer_count:,} carts...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        base_time = datetime.now(datetime.now().astimezone().tzinfo)
        for customer_id in customer_ids:
            created = base_time - timedelta(days=random.randint(0, 30))
            buffer.write(f"{customer_id}\t{created.isoformat()}\n")
        
        buffer.seek(0)
        cur.copy_from(buffer, "carts", columns=["customer_id", "created_at"])
        conn.commit()

def load_cart_items(conn: psycopg.Connection) -> None:
    log_progress("Loading cart items...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM carts ORDER BY id")
        cart_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        for cart_id in cart_ids:
            # 1-5 items per cart
            item_count = random.randint(1, 5)
            for _ in range(item_count):
                product_id = random.choice(product_ids)
                quantity = random.randint(1, 10)
                buffer.write(f"{cart_id}\t{product_id}\t{quantity}\n")
                row_count += 1
                
                if row_count % 1000000 == 0:
                    log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "cart_items", columns=["cart_id", "product_id", "quantity"])
        conn.commit()

def load_coupons(conn: psycopg.Connection) -> None:
    log_progress("Loading coupons...")
    
    with conn.cursor() as cur:
        buffer = StringIO()
        for i in range(100):
            code = f"COUPON{i+1:05d}"
            discount = random.randint(5, 50)
            created = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=random.randint(1, 365))
            buffer.write(f"{code}\t{discount}\t{created.isoformat()}\n")
        
        buffer.seek(0)
        cur.copy_from(buffer, "coupons", columns=["code", "discount_rate", "created_at"])
        conn.commit()

def load_orders(conn: psycopg.Connection, order_count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {order_count:,} orders...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id, prefecture FROM customers ORDER BY id")
        customer_prefs = {row[0]: row[1] for row in cur.fetchall()}
        customer_ids = list(customer_prefs.keys())
        
        buffer = StringIO()
        base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
        
        for i in range(order_count):
            customer_id = random.choice(customer_ids)
            
            # Skewed status distribution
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
            
            # Correlated shipping prefecture
            if random.random() < 0.80:
                shipping_prefecture = customer_prefs[customer_id]
            else:
                shipping_prefecture = random.choice(pool.prefectures)
            
            total_amount = random.randint(1000, 100000)
            
            buffer.write(f"{customer_id}\t{status}\t{ordered.isoformat()}\t{total_amount}\t{shipping_prefecture}\n")
            
            if (i + 1) % 1000000 == 0:
                log_progress(f"  {i + 1:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "orders", columns=["customer_id", "status", "ordered_at", "total_amount", "shipping_prefecture"])
        conn.commit()

def load_order_items(conn: psycopg.Connection, order_count: int) -> None:
    log_progress("Loading order items...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM orders ORDER BY id")
        order_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        for order_id in order_ids:
            # 1-5 items per order
            item_count = random.randint(1, 5)
            for _ in range(item_count):
                product_id = random.choice(product_ids)
                quantity = random.randint(1, 10)
                unit_price = random.randint(100, 50000)
                buffer.write(f"{order_id}\t{product_id}\t{quantity}\t{unit_price}\n")
                row_count += 1
                
                if row_count % 1000000 == 0:
                    log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "order_items", columns=["order_id", "product_id", "quantity", "unit_price"])
        conn.commit()

def load_order_coupons(conn: psycopg.Connection, order_count: int) -> None:
    log_progress("Loading order coupons...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM orders ORDER BY id")
        order_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT code FROM coupons ORDER BY id")
        coupon_codes = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        applied = datetime.now(datetime.now().astimezone().tzinfo)
        
        for order_id in order_ids:
            # ~10% of orders get coupons
            if random.random() < 0.10:
                coupon_code = random.choice(coupon_codes)
                buffer.write(f"{order_id}\t{coupon_code}\t{applied.isoformat()}\n")
                row_count += 1
                
                if row_count % 1000000 == 0:
                    log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "order_coupons", columns=["order_id", "coupon_code", "applied_at"])
        conn.commit()

def load_payments(conn: psycopg.Connection) -> None:
    log_progress("Loading payments...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM orders ORDER BY id")
        order_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        row_count = 0
        methods = ["credit_card", "bank_transfer", "convenience_store", "digital_wallet"]
        
        for order_id in order_ids:
            method = random.choice(methods)
            amount = random.randint(1000, 100000)
            paid = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=random.randint(0, 730))
            
            buffer.write(f"{order_id}\t{method}\t{amount}\t{paid.isoformat()}\n")
            row_count += 1
            
            if row_count % 1000000 == 0:
                log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "payments", columns=["order_id", "method", "amount", "paid_at"])
        conn.commit()

def load_shipments(conn: psycopg.Connection) -> None:
    log_progress("Loading shipments...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id, ordered_at FROM orders ORDER BY id")
        orders = cur.fetchall()
        
        buffer = StringIO()
        row_count = 0
        carriers = ["Yamato", "Sagawa", "Japan Post", "Amazon Logistics"]
        
        for order_id, ordered_at in orders:
            carrier = random.choice(carriers)
            shipped = ordered_at + timedelta(days=random.randint(1, 7))
            delivered = shipped + timedelta(days=random.randint(1, 14))
            
            buffer.write(f"{order_id}\t{carrier}\t{shipped.isoformat()}\t{delivered.isoformat()}\n")
            row_count += 1
            
            if row_count % 1000000 == 0:
                log_progress(f"  {row_count:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "shipments", columns=["order_id", "carrier", "shipped_at", "delivered_at"])
        conn.commit()

def load_reviews(conn: psycopg.Connection, count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {count:,} reviews...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
        
        for i in range(count):
            product_id = random.choice(product_ids)
            customer_id = random.choice(customer_ids)
            rating = random.randint(1, 5)
            body = random.choice(pool.review_patterns)
            created = base_time + timedelta(days=random.randint(0, 730))
            
            buffer.write(f"{product_id}\t{customer_id}\t{rating}\t{body}\t{created.isoformat()}\n")
            
            if (i + 1) % 1000000 == 0:
                log_progress(f"  {i + 1:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "reviews", columns=["product_id", "customer_id", "rating", "body", "created_at"])
        conn.commit()

def load_review_comments(conn: psycopg.Connection, count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {count:,} review comments...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM reviews ORDER BY id")
        review_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
        
        for review_id in review_ids:
            # 0-3 comments per review
            comment_count = random.randint(0, 3)
            for _ in range(comment_count):
                customer_id = random.choice(customer_ids)
                body = random.choice(pool.review_patterns)
                created = base_time + timedelta(days=random.randint(0, 730))
                
                buffer.write(f"{review_id}\t{customer_id}\t{body}\t{created.isoformat()}\n")
        
        buffer.seek(0)
        cur.copy_from(buffer, "review_comments", columns=["review_id", "customer_id", "body", "created_at"])
        conn.commit()
        log_progress("  review comments loaded")

def load_access_logs(conn: psycopg.Connection, count: int, pool: SeedPool) -> None:
    log_progress(f"Loading {count:,} access logs...")
    
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM customers ORDER BY id")
        customer_ids = [row[0] for row in cur.fetchall()]
        cur.execute("SELECT id FROM products ORDER BY id")
        product_ids = [row[0] for row in cur.fetchall()]
        
        buffer = StringIO()
        base_time = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(days=730)
        devices = ["mobile", "desktop", "tablet"]
        paths = ["/", "/products", "/orders", "/cart", "/account"]
        
        for i in range(count):
            customer_id = random.choice(customer_ids) if random.random() < 0.7 else None
            product_id = random.choice(product_ids) if random.random() < 0.5 else None
            occurred = base_time + timedelta(days=random.randint(0, 730), seconds=random.randint(0, 86400))
            path = random.choice(paths)
            user_agent = f"Mozilla {random.randint(1, 100)}"
            metadata = {
                "device": random.choice(devices),
                "referrer": random.choice(["google", "direct", "social"])
            }
            
            buffer.write(f"{customer_id or '\\N'}\t{product_id or '\\N'}\t{occurred.isoformat()}\t{path}\t{user_agent}\t{str(metadata).replace(chr(39), '\"')}\n")
            
            if (i + 1) % 1000000 == 0:
                log_progress(f"  {i + 1:,} rows")
        
        buffer.seek(0)
        cur.copy_from(buffer, "access_logs", columns=["customer_id", "product_id", "occurred_at", "path", "user_agent", "metadata"])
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
            load_tags(conn, pool)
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
