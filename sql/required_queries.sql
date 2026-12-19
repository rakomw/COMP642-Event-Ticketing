-- SQL-1: All events at a venue
SELECT e.id, e.title, e.category, e.starts_at, v.name AS venue
FROM events e
JOIN venues v ON v.id = e.venue_id
WHERE v.id = :venue_id
ORDER BY e.starts_at, e.id;

-- SQL-2: Tickets purchased by a user
SELECT o.id AS order_id, e.title AS event, tt.name AS ticket_type,
       oi.quantity, oi.unit_price_cents, o.created_at
FROM users u
JOIN orders o ON o.user_id = u.id
JOIN order_items oi ON oi.order_id = o.id
JOIN ticket_types tt ON tt.id = oi.ticket_type_id
JOIN events e ON e.id = tt.event_id
WHERE u.id = :user_id AND o.status = 'paid'
ORDER BY o.created_at DESC, o.id, oi.id;

-- SQL-3: Total tickets sold per event
SELECT e.id, e.title, COALESCE(SUM(tt.sold_count), 0) AS tickets_sold
FROM events e
LEFT JOIN ticket_types tt ON tt.event_id = e.id
GROUP BY e.id
ORDER BY tickets_sold DESC, e.id;

-- SQL-4: Remaining inventory for an event
SELECT e.id, e.title, tt.id AS ticket_type_id, tt.name AS ticket_type,
       tt.capacity - tt.sold_count AS type_remaining,
       COALESCE(SUM(tt.capacity - tt.sold_count) OVER (PARTITION BY e.id), 0) AS event_remaining
FROM events e
LEFT JOIN ticket_types tt ON tt.event_id = e.id
WHERE e.id = :event_id
ORDER BY tt.id;

-- SQL-5: Total revenue per event
SELECT e.id, e.title,
       COALESCE(SUM(oi.quantity * oi.unit_price_cents::numeric)
           FILTER (WHERE o.status = 'paid'), 0) AS revenue_cents
FROM events e
LEFT JOIN ticket_types tt ON tt.event_id = e.id
LEFT JOIN order_items oi ON oi.ticket_type_id = tt.id
LEFT JOIN orders o ON o.id = oi.order_id
GROUP BY e.id
ORDER BY revenue_cents DESC, e.id;

-- SQL-6: Customers who purchased the most tickets
SELECT u.id, u.display_name, SUM(oi.quantity) AS tickets_purchased
FROM users u
JOIN orders o ON o.user_id = u.id
JOIN order_items oi ON oi.order_id = o.id
WHERE o.status = 'paid'
GROUP BY u.id
ORDER BY tickets_purchased DESC, u.id
LIMIT :customer_limit;

-- SQL-7: Events whose ticket sales exceed a threshold
SELECT e.id, e.title, SUM(oi.quantity) AS tickets_sold
FROM events e
JOIN ticket_types tt ON tt.event_id = e.id
JOIN order_items oi ON oi.ticket_type_id = tt.id
JOIN orders o ON o.id = oi.order_id
WHERE o.status = 'paid'
GROUP BY e.id
HAVING SUM(oi.quantity) > :threshold_tickets
ORDER BY tickets_sold DESC, e.id;

-- SQL-8: Monthly ticket revenue in UTC
SELECT date_trunc('month', o.created_at AT TIME ZONE 'UTC')::date AS month,
       SUM(oi.quantity * oi.unit_price_cents::numeric) AS revenue_cents
FROM orders o
JOIN order_items oi ON oi.order_id = o.id
JOIN ticket_types tt ON tt.id = oi.ticket_type_id
WHERE o.status = 'paid'
GROUP BY 1
ORDER BY 1;
