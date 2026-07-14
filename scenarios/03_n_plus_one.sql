-- シナリオ3: N+1 / prefetch_related相当の劣化
-- 商品一覧40件それぞれについて、行ごとにproduct_images/reviewsを取得する
-- (Django ORMで prefetch_related を使わずループで叩くのと同じ形)

-- === BEFORE (N+1、擬似コード) ===
-- for product in products[:40]:
--     images = SELECT * FROM product_images WHERE product_id = product.id;   -- 40回
--     reviews = SELECT * FROM reviews        WHERE product_id = product.id;  -- 40回
-- 合計80回の往復。product_images/reviewsにproduct_idのインデックスも無いため
-- 1回ごとに全件Seq Scanが走る。実測 4844ms (80クエリ合計)

-- === FIX ===
CREATE INDEX idx_product_images_product_id ON product_images (product_id);
CREATE INDEX idx_reviews_product_id ON reviews (product_id);

-- === AFTER (バッチ取得、prefetch_related相当) ===
SELECT * FROM product_images WHERE product_id = ANY(ARRAY[1001,1002, /* ... 40件 */ 1040]);
SELECT * FROM reviews        WHERE product_id = ANY(ARRAY[1001,1002, /* ... 40件 */ 1040]);
-- 合計2回の往復。実測 63ms
