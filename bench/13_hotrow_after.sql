WITH bucket AS (
  SELECT id FROM inventories
  WHERE product_id = 1 AND stock > 0
  ORDER BY random()
  LIMIT 1
  FOR UPDATE SKIP LOCKED
)
UPDATE inventories SET stock = stock - 1 WHERE id = (SELECT id FROM bucket);
