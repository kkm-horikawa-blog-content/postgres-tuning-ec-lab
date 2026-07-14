#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

container_id="$(docker compose ps -q postgres)"
if [[ -z "$container_id" ]]; then
  echo "postgres container is not running" >&2
  exit 1
fi

docker cp bench/13_hotrow_before.sql "${container_id}:/tmp/13_hotrow_before.sql"
docker cp bench/13_hotrow_after.sql "${container_id}:/tmp/13_hotrow_after.sql"

psql_exec() {
  docker compose exec -T postgres psql -U lab -d ectuning -v ON_ERROR_STOP=1 "$@"
}

reset_single_row() {
  psql_exec <<'SQL' >/dev/null
DO $$
DECLARE
  keep_id bigint;
  warehouse bigint;
BEGIN
  SELECT id INTO warehouse FROM warehouses ORDER BY id LIMIT 1;
  IF warehouse IS NULL THEN
    RAISE EXCEPTION 'warehouses table has no rows';
  END IF;

  IF NOT EXISTS (SELECT 1 FROM inventories WHERE product_id = 1) THEN
    INSERT INTO inventories (product_id, warehouse_id, stock)
    VALUES (1, warehouse, 10000000);
  END IF;

  SELECT id INTO keep_id FROM inventories WHERE product_id = 1 ORDER BY id LIMIT 1;
  DELETE FROM inventories WHERE product_id = 1 AND id <> keep_id;
  UPDATE inventories SET stock = 10000000 WHERE product_id = 1;
END $$;
SQL
}

setup_bucket_rows() {
  psql_exec <<'SQL' >/dev/null
WITH first_warehouse AS (
  SELECT id FROM warehouses ORDER BY id LIMIT 1
),
needed AS (
  SELECT GREATEST(0, 16 - count(*))::int AS rows_needed
  FROM inventories
  WHERE product_id = 1
)
INSERT INTO inventories (product_id, warehouse_id, stock)
SELECT 1, first_warehouse.id, 10000000
FROM first_warehouse, needed, generate_series(1, needed.rows_needed);

UPDATE inventories SET stock = 10000000 WHERE product_id = 1;
SQL
}

run_pgbench() {
  local concurrency="$1"
  local script="$2"
  docker compose exec -T postgres pgbench \
    -U lab -d ectuning \
    -c "$concurrency" -j "$concurrency" -T 8 \
    -f "/tmp/${script}" 2>&1
}

parse_tps() {
  sed -nE 's/^tps = ([0-9.]+) \(without initial connection time\)$/\1/p' | tail -1
}

parse_latency() {
  sed -nE 's/^latency average = ([0-9.]+) ms$/\1/p' | tail -1
}

printf "%-12s %-10s %-14s %-14s\n" "concurrency" "case" "tps" "latency_ms"
printf "%-12s %-10s %-14s %-14s\n" "-----------" "----------" "--------------" "--------------"

for concurrency in 1 8 32 64; do
  reset_single_row
  before_output="$(run_pgbench "$concurrency" 13_hotrow_before.sql)"
  before_tps="$(printf '%s\n' "$before_output" | parse_tps)"
  before_latency="$(printf '%s\n' "$before_output" | parse_latency)"
  printf "%-12s %-10s %-14s %-14s\n" "$concurrency" "before" "$before_tps" "$before_latency"

  reset_single_row
  setup_bucket_rows
  after_output="$(run_pgbench "$concurrency" 13_hotrow_after.sql)"
  after_tps="$(printf '%s\n' "$after_output" | parse_tps)"
  after_latency="$(printf '%s\n' "$after_output" | parse_latency)"
  printf "%-12s %-10s %-14s %-14s\n" "$concurrency" "after" "$after_tps" "$after_latency"
done
