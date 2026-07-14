#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DSN = "postgresql://lab:lab@localhost:5455/ectuning"
EXECUTION_TIME_RE = re.compile(r"Execution Time:\s+([0-9.]+)\s+ms")


@dataclass(frozen=True)
class Measurement:
    label: str
    ms: float
    detail: str


@dataclass(frozen=True)
class ExplainScenario:
    number: str
    title: str
    before_query: str
    reset: tuple[str, ...] = ()
    fix: tuple[str, ...] = ()
    after_query: str | None = None
    setup: tuple[str, ...] = ()
    before_setup: tuple[str, ...] = ()
    after_setup: tuple[str, ...] = ()
    statement_timeout_ms: int | None = None


Runner = Callable[[Any], None]


def normalize_scenario(value: str) -> str:
    if value == "all":
        return value
    if value.isdigit():
        value = value.zfill(2)
    if value not in SCENARIOS:
        raise SystemExit(f"unknown scenario: {value}")
    return value


def execute_statements(conn: Any, statements: Iterable[str]) -> None:
    for statement in statements:
        if statement.strip():
            conn.execute(statement)


def explain(
    conn: Any,
    label: str,
    query: str,
    params: tuple[object, ...] | None = None,
    pre_statements: Iterable[str] = (),
    statement_timeout_ms: int | None = None,
) -> Measurement:
    execute_statements(conn, pre_statements)
    if statement_timeout_ms is not None:
        conn.execute(f"SET statement_timeout = {statement_timeout_ms}")

    try:
        rows = conn.execute(
            f"EXPLAIN (ANALYZE, BUFFERS) {query.rstrip().rstrip(';')}",
            params,
        ).fetchall()
    finally:
        if statement_timeout_ms is not None:
            conn.execute("SET statement_timeout = 0")

    plan = "\n".join(row[0] for row in rows)
    match = EXECUTION_TIME_RE.search(plan)
    if not match:
        raise RuntimeError(f"Execution Time not found in EXPLAIN output for {label}")
    return Measurement(label=label, ms=float(match.group(1)), detail=plan)


def timed_roundtrip(label: str, fn: Callable[[], str]) -> Measurement:
    started = time.perf_counter()
    detail = fn()
    elapsed_ms = (time.perf_counter() - started) * 1000
    return Measurement(label=label, ms=elapsed_ms, detail=detail)


def print_heading(number: str, title: str) -> None:
    print(f"\n=== Scenario {number}: {title} ===")


def print_measurement(measurement: Measurement) -> None:
    print(f"\n--- {measurement.label}: {measurement.ms:.3f} ms ---")
    print(measurement.detail)


def print_summary(rows: list[Measurement], speedup_from: int = 0, speedup_to: int = 1) -> None:
    print("\nSummary")
    print("label        ms")
    print("-----------  ------------")
    for row in rows:
        print(f"{row.label:<11}  {row.ms:>12.3f}")
    before = rows[speedup_from].ms
    after = rows[speedup_to].ms
    if after <= 0:
        print("speedup      n/a")
    else:
        print(f"speedup      {before / after:.2f}x")


def run_explain_scenario(conn: Any, scenario: ExplainScenario) -> None:
    print_heading(scenario.number, scenario.title)
    execute_statements(conn, scenario.reset)
    execute_statements(conn, scenario.setup)

    before = explain(
        conn,
        "before",
        scenario.before_query,
        pre_statements=scenario.before_setup,
        statement_timeout_ms=scenario.statement_timeout_ms,
    )
    execute_statements(conn, scenario.fix)
    after = explain(
        conn,
        "after",
        scenario.after_query or scenario.before_query,
        pre_statements=scenario.after_setup,
        statement_timeout_ms=scenario.statement_timeout_ms,
    )
    conn.execute("SET work_mem = DEFAULT")

    print_measurement(before)
    print_measurement(after)
    print_summary([before, after])


def run_03(conn: Any) -> None:
    print_heading("03", "N+1 -> batch")
    execute_statements(
        conn,
        (
            "DROP INDEX IF EXISTS idx_product_images_product_id",
            "DROP INDEX IF EXISTS idx_reviews_product_id",
        ),
    )

    product_query = "SELECT id FROM products ORDER BY id LIMIT 40 OFFSET 1000"

    def before_work() -> str:
        product_ids = [row[0] for row in conn.execute(product_query).fetchall()]
        image_rows = 0
        review_rows = 0
        for product_id in product_ids:
            image_rows += len(
                conn.execute(
                    "SELECT * FROM product_images WHERE product_id = %s",
                    (product_id,),
                ).fetchall()
            )
            review_rows += len(
                conn.execute(
                    "SELECT * FROM reviews WHERE product_id = %s",
                    (product_id,),
                ).fetchall()
            )
        return (
            "SELECT id FROM products ORDER BY id LIMIT 40 OFFSET 1000\n"
            "40 products; 80 child queries\n"
            f"product_images rows={image_rows}, reviews rows={review_rows}"
        )

    before = timed_roundtrip("before", before_work)
    execute_statements(
        conn,
        (
            "CREATE INDEX idx_product_images_product_id ON product_images (product_id)",
            "CREATE INDEX idx_reviews_product_id ON reviews (product_id)",
        ),
    )

    def after_work() -> str:
        product_ids = [row[0] for row in conn.execute(product_query).fetchall()]
        image_rows = len(
            conn.execute(
                "SELECT * FROM product_images WHERE product_id = ANY(%s)",
                (product_ids,),
            ).fetchall()
        )
        review_rows = len(
            conn.execute(
                "SELECT * FROM reviews WHERE product_id = ANY(%s)",
                (product_ids,),
            ).fetchall()
        )
        return (
            "SELECT id FROM products ORDER BY id LIMIT 40 OFFSET 1000\n"
            "40 products; 2 child queries with ANY(%s)\n"
            f"product_images rows={image_rows}, reviews rows={review_rows}"
        )

    after = timed_roundtrip("after", after_work)
    print_measurement(before)
    print_measurement(after)
    print_summary([before, after])


def run_04(conn: Any) -> None:
    print_heading("04", "unnecessary JOIN + work_mem + materialized view")
    conn.execute("DROP MATERIALIZED VIEW IF EXISTS mv_prefecture_category_sales")

    stage1_query = """
SELECT c.prefecture, pc.name AS category, SUM(oi.quantity * oi.unit_price) AS revenue
FROM orders o
JOIN customers c ON c.id = o.customer_id
JOIN order_items oi ON oi.order_id = o.id
JOIN products p ON p.id = oi.product_id
JOIN product_categories pc ON pc.id = p.category_id
JOIN payments pay ON pay.order_id = o.id
JOIN shipments s ON s.order_id = o.id
WHERE o.status = 'completed'
GROUP BY c.prefecture, pc.name
"""
    stage2_query = """
SELECT c.prefecture, pc.name AS category, SUM(oi.quantity * oi.unit_price) AS revenue
FROM orders o
JOIN customers c ON c.id = o.customer_id
JOIN order_items oi ON oi.order_id = o.id
JOIN products p ON p.id = oi.product_id
JOIN product_categories pc ON pc.id = p.category_id
WHERE o.status = 'completed'
GROUP BY c.prefecture, pc.name
"""
    stage1 = explain(conn, "stage1", stage1_query)
    stage2 = explain(conn, "stage2", stage2_query, pre_statements=("SET work_mem='64MB'",))
    conn.execute(
        """
CREATE MATERIALIZED VIEW mv_prefecture_category_sales AS
SELECT c.prefecture, pc.name AS category, SUM(oi.quantity * oi.unit_price) AS revenue
FROM orders o
JOIN customers c ON c.id = o.customer_id
JOIN order_items oi ON oi.order_id = o.id
JOIN products p ON p.id = oi.product_id
JOIN product_categories pc ON pc.id = p.category_id
WHERE o.status = 'completed'
GROUP BY c.prefecture, pc.name
"""
    )
    stage3 = explain(conn, "stage3", "SELECT * FROM mv_prefecture_category_sales")
    conn.execute("SET work_mem = DEFAULT")

    print_measurement(stage1)
    print_measurement(stage2)
    print_measurement(stage3)
    print_summary([stage1, stage2, stage3], speedup_from=0, speedup_to=2)


def run_12(conn: Any) -> None:
    print_heading("12", "partial index")
    conn.execute("DROP INDEX IF EXISTS idx_orders_cancelled_orderedat")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_orders_status_pref_orderedat "
        "ON orders (status, shipping_prefecture, ordered_at DESC)"
    )
    query = """
SELECT id, customer_id, ordered_at, total_amount
FROM orders
WHERE status = 'cancelled'
ORDER BY ordered_at DESC
LIMIT 100
"""
    before = explain(conn, "before", query)
    conn.execute(
        "CREATE INDEX idx_orders_cancelled_orderedat "
        "ON orders (ordered_at DESC) WHERE status = 'cancelled'"
    )
    after = explain(conn, "after", query)

    rows = conn.execute(
        """
SELECT name, bytes, pg_size_pretty(bytes)
FROM (
  SELECT 'idx_orders_status_pref_orderedat' AS name,
         pg_relation_size(to_regclass('idx_orders_status_pref_orderedat')) AS bytes
  UNION ALL
  SELECT 'idx_orders_cancelled_orderedat' AS name,
         pg_relation_size(to_regclass('idx_orders_cancelled_orderedat')) AS bytes
) s
"""
    ).fetchall()
    size_detail = "\n".join(f"{name}: {pretty} ({bytes_} bytes)" for name, bytes_, pretty in rows)

    print_measurement(before)
    print_measurement(after)
    print_summary([before, after])
    print("\nIndex sizes")
    print(size_detail)


def month_after(month: date) -> date:
    if month.month == 12:
        return date(month.year + 1, 1, 1)
    return date(month.year, month.month + 1, 1)


def execute_sql_script(conn: Any, script: str) -> None:
    for statement in script.split(";"):
        if statement.strip():
            conn.execute(statement)


def ensure_partitions(conn: Any) -> None:
    partition_count = conn.execute(
        """
SELECT count(*)
FROM pg_inherits
WHERE inhparent = 'access_logs_by_month'::regclass
"""
    ).fetchone()[0]
    if partition_count == 0:
        script = (ROOT / "sql" / "partitions.sql").read_text()
        execute_sql_script(conn, script)


def ensure_partition_data(conn: Any) -> None:
    has_rows = conn.execute("SELECT EXISTS (SELECT 1 FROM access_logs_by_month LIMIT 1)").fetchone()[0]
    if has_rows:
        return
    conn.execute(
        """
INSERT INTO access_logs_by_month (
  id, customer_id, product_id, occurred_at, path, user_agent, metadata
)
SELECT id, customer_id, product_id, occurred_at, path, user_agent, metadata
FROM access_logs
"""
    )


def common_search_month(conn: Any) -> date:
    month = conn.execute(
        """
WITH base_months AS (
  SELECT DISTINCT date_trunc('month', occurred_at)::date AS month FROM access_logs
),
partition_months AS (
  SELECT DISTINCT date_trunc('month', occurred_at)::date AS month FROM access_logs_by_month
)
SELECT max(base_months.month)
FROM base_months
JOIN partition_months USING (month)
"""
    ).fetchone()[0]
    if month is None:
        raise RuntimeError("no common month remains in access_logs and access_logs_by_month")
    return month


def oldest_data_month(conn: Any, table: str) -> date | None:
    from psycopg import sql

    return conn.execute(
        sql.SQL("SELECT date_trunc('month', min(occurred_at))::date FROM {}").format(
            sql.Identifier(table)
        )
    ).fetchone()[0]


def oldest_partition(conn: Any) -> tuple[str, date] | None:
    rows = conn.execute(
        """
SELECT child.relname
FROM pg_inherits i
JOIN pg_class child ON child.oid = i.inhrelid
WHERE i.inhparent = 'access_logs_by_month'::regclass
ORDER BY child.relname
"""
    ).fetchall()
    for (name,) in rows:
        match = re.fullmatch(r"access_logs_y(\d{4})m(\d{2})", name)
        if match:
            return name, date(int(match.group(1)), int(match.group(2)), 1)
    return None


def run_14(conn: Any) -> None:
    from psycopg import sql

    print_heading("14", "partitioning")
    ensure_partitions(conn)
    ensure_partition_data(conn)

    search_start = common_search_month(conn)
    search_end = month_after(search_start)
    before_query = "SELECT count(*) FROM access_logs WHERE occurred_at >= %s AND occurred_at < %s"
    after_query = "SELECT count(*) FROM access_logs_by_month WHERE occurred_at >= %s AND occurred_at < %s"
    before_search = explain(conn, "before_query", before_query, (search_start, search_end))
    after_search = explain(conn, "after_query", after_query, (search_start, search_end))

    delete_start = oldest_data_month(conn, "access_logs")
    if delete_start is None:
        raise RuntimeError("no rows remain in access_logs for DELETE measurement")
    delete_end = month_after(delete_start)
    before_delete = explain(
        conn,
        "before_delete",
        "DELETE FROM access_logs WHERE occurred_at >= %s AND occurred_at < %s",
        (delete_start, delete_end),
    )

    partition = oldest_partition(conn)
    if partition is None:
        raise RuntimeError("no partitions remain under access_logs_by_month")
    partition_name, partition_month = partition

    def detach_and_drop() -> str:
        conn.execute(
            sql.SQL("ALTER TABLE access_logs_by_month DETACH PARTITION {}").format(
                sql.Identifier(partition_name)
            )
        )
        conn.execute(sql.SQL("DROP TABLE {}").format(sql.Identifier(partition_name)))
        return (
            f"ALTER TABLE access_logs_by_month DETACH PARTITION {partition_name};\n"
            f"DROP TABLE {partition_name};\n"
            f"partition_month={partition_month.isoformat()}"
        )

    after_delete = timed_roundtrip("after_delete", detach_and_drop)

    print(f"search_month={search_start.isoformat()}..{search_end.isoformat()}")
    print(f"delete_month_before={delete_start.isoformat()}..{delete_end.isoformat()}")
    print_measurement(before_search)
    print_measurement(after_search)
    print_summary([before_search, after_search])
    print_measurement(before_delete)
    print_measurement(after_delete)
    print_summary([before_delete, after_delete])


def run_13(_: Any) -> None:
    print_heading("13", "hot row contention")
    subprocess.run(["bash", str(ROOT / "bench" / "run_hotrow_bench.sh")], cwd=ROOT, check=True)


def scenario(number: str, title: str, runner: Runner) -> tuple[str, str, Runner]:
    return number, title, runner


def build_explain_runner(config: ExplainScenario) -> Runner:
    return lambda conn: run_explain_scenario(conn, config)


SCENARIOS: dict[str, tuple[str, Runner]] = {
    number: (title, runner)
    for number, title, runner in (
        scenario(
            "01",
            "FK missing index deep JOIN",
            build_explain_runner(
                ExplainScenario(
                    number="01",
                    title="FK missing index deep JOIN",
                    reset=(
                        "DROP INDEX IF EXISTS idx_orders_customer_id",
                        "DROP INDEX IF EXISTS idx_order_items_order_id",
                    ),
                    before_query="""
SELECT o.id AS order_id, o.ordered_at, oi.product_id, oi.quantity, oi.unit_price
FROM customers c
JOIN orders o ON o.customer_id = c.id
JOIN order_items oi ON oi.order_id = o.id
WHERE c.email = 'user00149999@example.com'
""",
                    fix=(
                        "CREATE INDEX idx_orders_customer_id ON orders (customer_id)",
                        "CREATE INDEX idx_order_items_order_id ON order_items (order_id)",
                    ),
                )
            ),
        ),
        scenario(
            "02",
            "non-FK join",
            build_explain_runner(
                ExplainScenario(
                    number="02",
                    title="non-FK join",
                    reset=("DROP INDEX IF EXISTS idx_order_coupons_code",),
                    before_query="""
SELECT o.id, o.customer_id, o.total_amount, oc.applied_at
FROM order_coupons oc JOIN orders o ON o.id = oc.order_id
WHERE oc.coupon_code = 'COUPON00001'
""",
                    fix=("CREATE INDEX idx_order_coupons_code ON order_coupons (coupon_code)",),
                )
            ),
        ),
        scenario("03", "N+1 -> batch", run_03),
        scenario("04", "unnecessary JOIN + work_mem + materialized view", run_04),
        scenario(
            "05",
            "composite index",
            build_explain_runner(
                ExplainScenario(
                    number="05",
                    title="composite index",
                    reset=("DROP INDEX IF EXISTS idx_orders_status_pref_orderedat",),
                    before_query="""
SELECT id, customer_id, ordered_at, total_amount FROM orders WHERE status = 'pending' AND shipping_prefecture = '東京都' ORDER BY ordered_at DESC LIMIT 50
""",
                    fix=(
                        "CREATE INDEX idx_orders_status_pref_orderedat ON orders (status, shipping_prefecture, ordered_at DESC)",
                    ),
                )
            ),
        ),
        scenario(
            "06",
            "pg_trgm",
            build_explain_runner(
                ExplainScenario(
                    number="06",
                    title="pg_trgm",
                    reset=("DROP INDEX IF EXISTS idx_access_logs_useragent_trgm",),
                    before_query="SELECT id FROM access_logs WHERE user_agent ILIKE '%Mozilla 42%'",
                    fix=(
                        "CREATE EXTENSION IF NOT EXISTS pg_trgm",
                        "CREATE INDEX idx_access_logs_useragent_trgm ON access_logs USING gin (user_agent gin_trgm_ops)",
                    ),
                    after_setup=("SET work_mem='64MB'",),
                )
            ),
        ),
        scenario(
            "07",
            "OFFSET -> keyset",
            build_explain_runner(
                ExplainScenario(
                    number="07",
                    title="OFFSET -> keyset",
                    before_query="SELECT id, product_id, rating, created_at FROM reviews ORDER BY id OFFSET 1900000 LIMIT 20",
                    after_query="SELECT id, product_id, rating, created_at FROM reviews WHERE id > 1900000 ORDER BY id LIMIT 20",
                )
            ),
        ),
        scenario(
            "08",
            "COUNT estimate",
            build_explain_runner(
                ExplainScenario(
                    number="08",
                    title="COUNT estimate",
                    before_query="SELECT count(*) FROM access_logs",
                    after_query="SELECT reltuples::bigint AS estimated_count FROM pg_class WHERE relname = 'access_logs'",
                )
            ),
        ),
        scenario(
            "09",
            "correlated subquery -> LATERAL",
            build_explain_runner(
                ExplainScenario(
                    number="09",
                    title="correlated subquery -> LATERAL",
                    reset=("DROP INDEX IF EXISTS idx_orders_customer_orderedat",),
                    before_query="""
SELECT c.id, c.name,
  (SELECT o.id FROM orders o WHERE o.customer_id = c.id ORDER BY o.ordered_at DESC LIMIT 1) AS latest_order_id,
  (SELECT o.total_amount FROM orders o WHERE o.customer_id = c.id ORDER BY o.ordered_at DESC LIMIT 1) AS latest_amount
FROM customers c
""",
                    fix=(
                        "CREATE INDEX idx_orders_customer_orderedat ON orders (customer_id, ordered_at DESC)",
                    ),
                    after_query="""
SELECT c.id, c.name, lo.id AS latest_order_id, lo.total_amount AS latest_amount
FROM customers c
LEFT JOIN LATERAL (
  SELECT o.id, o.total_amount FROM orders o WHERE o.customer_id = c.id ORDER BY o.ordered_at DESC LIMIT 1
) lo ON true
""",
                    statement_timeout_ms=120000,
                )
            ),
        ),
        scenario(
            "10",
            "extended statistics",
            build_explain_runner(
                ExplainScenario(
                    number="10",
                    title="extended statistics",
                    reset=(
                        "DROP STATISTICS IF EXISTS stx_orders_pref_mcv",
                        "ALTER TABLE orders DROP COLUMN IF EXISTS customer_prefecture",
                    ),
                    setup=(
                        "ALTER TABLE orders ADD COLUMN customer_prefecture VARCHAR(10)",
                        "UPDATE orders o SET customer_prefecture = c.prefecture FROM customers c WHERE c.id = o.customer_id",
                        "ANALYZE orders",
                    ),
                    before_query="""
SELECT o.id, oi.product_id, oi.quantity
FROM orders o JOIN order_items oi ON oi.order_id = o.id
WHERE o.customer_prefecture = '東京都' AND o.shipping_prefecture = '東京都'
""",
                    fix=(
                        "CREATE STATISTICS stx_orders_pref_mcv (mcv) ON customer_prefecture, shipping_prefecture FROM orders",
                        "ANALYZE orders",
                    ),
                )
            ),
        ),
        scenario(
            "11",
            "JSONB GIN",
            build_explain_runner(
                ExplainScenario(
                    number="11",
                    title="JSONB GIN",
                    reset=("DROP INDEX IF EXISTS idx_products_attributes_gin",),
                    before_query="""SELECT id, name, price, attributes FROM products WHERE attributes @> '{"color": "赤", "size": "M"}'""",
                    fix=("CREATE INDEX idx_products_attributes_gin ON products USING gin (attributes jsonb_path_ops)",),
                )
            ),
        ),
        scenario("12", "partial index", run_12),
        scenario("13", "hot row contention", run_13),
        scenario("14", "partitioning", run_14),
        scenario(
            "15",
            "work_mem spill",
            build_explain_runner(
                ExplainScenario(
                    number="15",
                    title="work_mem spill",
                    before_query="""
SELECT customer_id, count(*) AS cnt
FROM access_logs
WHERE customer_id IS NOT NULL
GROUP BY customer_id
ORDER BY cnt DESC
LIMIT 20
""",
                    after_query="""
SELECT customer_id, count(*) AS cnt
FROM access_logs
WHERE customer_id IS NOT NULL
GROUP BY customer_id
ORDER BY cnt DESC
LIMIT 20
""",
                    before_setup=("SET work_mem='4MB'",),
                    after_setup=("SET work_mem='256MB'",),
                )
            ),
        ),
    )
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run PostgreSQL tuning lab scenarios.")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help=f"PostgreSQL DSN (default: {DEFAULT_DSN})")
    parser.add_argument("--scenario", help="Scenario number such as 01, or all")
    parser.add_argument("--list", action="store_true", help="List available scenarios")
    args = parser.parse_args()
    if not args.list and not args.scenario:
        parser.error("--scenario or --list is required")
    return args


def print_list() -> None:
    print("Available scenarios")
    for number, (title, _) in SCENARIOS.items():
        print(f"{number}: {title}")


def main() -> int:
    args = parse_args()
    if args.list:
        print_list()
        return 0

    selected = normalize_scenario(args.scenario)
    scenario_numbers = list(SCENARIOS.keys()) if selected == "all" else [selected]

    if scenario_numbers == ["13"]:
        _, runner = SCENARIOS["13"]
        runner(None)
        return 0

    import psycopg

    with psycopg.connect(args.dsn, autocommit=True) as conn:
        for number in scenario_numbers:
            _, runner = SCENARIOS[number]
            runner(conn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
