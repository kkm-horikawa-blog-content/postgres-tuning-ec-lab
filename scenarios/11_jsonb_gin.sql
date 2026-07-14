-- シナリオ11: JSONB属性検索 → GIN(jsonb_path_ops)

-- === BEFORE ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, name, price, attributes
FROM products
WHERE attributes @> '{"color": "赤", "size": "M"}';
-- 実測 7.9ms (Seq Scan、商品5万件と小規模なため絶対値は小さい)

-- === FIX ===
CREATE INDEX idx_products_attributes_gin ON products USING gin (attributes jsonb_path_ops);

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, name, price, attributes
FROM products
WHERE attributes @> '{"color": "赤", "size": "M"}';
-- 実測 2.6ms (Bitmap Heap Scanに変化。約3倍)
