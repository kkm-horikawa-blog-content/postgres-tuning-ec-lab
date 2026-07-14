-- シナリオ2: 外部キー制約のない結合(非FK JOIN)
-- order_coupons.coupon_code は coupons.code への論理的な参照だが、
-- 物理的な外部キー制約は無いtext列。FKが無くてもインデックス設計の必要性は変わらない。

-- === BEFORE ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.id, o.customer_id, o.total_amount, oc.applied_at
FROM order_coupons oc
JOIN orders o ON o.id = oc.order_id
WHERE oc.coupon_code = 'COUPON00001';
-- 実測 65.7ms (Parallel Seq Scan on order_coupons)

-- === FIX ===
CREATE INDEX idx_order_coupons_code ON order_coupons (coupon_code);

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.id, o.customer_id, o.total_amount, oc.applied_at
FROM order_coupons oc
JOIN orders o ON o.id = oc.order_id
WHERE oc.coupon_code = 'COUPON00001';
-- 実測 27.8ms
