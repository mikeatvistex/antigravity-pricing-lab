-- Governed Semantic Layer Views for Price Optimization (analytics/METRICS.md)
-- All ad-hoc AI financial analysis must query these views, never raw order_lines.

DROP VIEW IF EXISTS v_governed_sales;
CREATE VIEW v_governed_sales AS
SELECT
    ol.line_id,
    ol.order_id,
    o.order_date,
    substr(o.order_date, 1, 4) AS order_year,
    substr(o.order_date, 1, 7) AS order_month,
    o.customer_id,
    c.name AS customer_name,
    c.sensitivity_class,
    c.discount_percent AS customer_discount_percent,
    ol.material_id,
    p.name AS product_name,
    ol.uom,
    p.margin_class,
    p.revenue_class,
    p.true_ped,
    ol.qty,
    ol.unit_cost_cents,
    ol.list_price_cents,
    ol.discount_amount_cents,
    ol.net_sale_amount_cents,
    ol.cogs_cents,
    ol.cts_cents,
    ol.is_contracted,
    (ol.net_sale_amount_cents - ol.cogs_cents) AS gross_margin_cents,
    (ol.net_sale_amount_cents - ol.cogs_cents - ol.cts_cents) AS net_margin_cents
FROM order_lines ol
JOIN orders o ON o.order_id = ol.order_id
JOIN products p ON p.material_id = ol.material_id
JOIN customers c ON c.customer_id = o.customer_id;

DROP VIEW IF EXISTS v_product_governed_constraints;
CREATE VIEW v_product_governed_constraints AS
WITH y2_econ AS (
    SELECT
        ol.material_id,
        SUM(ol.qty) AS y2_qty,
        SUM(ol.net_sale_amount_cents) AS y2_net_rev_cents,
        SUM(ol.cogs_cents) AS y2_cogs_cents,
        SUM(ol.cts_cents) AS y2_cts_cents,
        (SUM(ol.net_sale_amount_cents) / SUM(ol.qty)) AS y2_avg_net_cents,
        (SUM(ol.cogs_cents) / SUM(ol.qty)) AS y2_avg_cost_cents,
        (SUM(ol.cts_cents) / SUM(ol.qty)) AS y2_avg_cts_unit_cents,
        ((SUM(ol.cogs_cents) + SUM(ol.cts_cents)) / SUM(ol.qty)) AS y2_unit_total_cost_cents
    FROM order_lines ol
    JOIN orders o ON o.order_id = ol.order_id
    WHERE o.order_date LIKE '2026-%'
    GROUP BY ol.material_id
)
SELECT
    p.material_id,
    p.name AS product_name,
    p.uom,
    p.margin_class,
    p.revenue_class,
    p.true_ped,
    y2.y2_qty,
    y2.y2_net_rev_cents,
    y2.y2_avg_net_cents,
    y2.y2_avg_cost_cents,
    y2.y2_avg_cts_unit_cents,
    y2.y2_unit_total_cost_cents,
    cp.competitor_price_cents,
    cc.delta_pct AS p1_comp_delta_pct,
    CAST(ROUND(cp.competitor_price_cents * (1.0 + cc.delta_pct / 100.0)) AS INTEGER) AS p1_comp_cap_cents,
    mc.min_margin_pct AS p2_min_margin_pct,
    CAST(ROUND(y2.y2_unit_total_cost_cents / (1.0 - mc.min_margin_pct / 100.0) + 0.4999) AS INTEGER) AS p2_margin_floor_cents,
    CASE
        WHEN CAST(ROUND(y2.y2_unit_total_cost_cents / (1.0 - mc.min_margin_pct / 100.0) + 0.4999) AS INTEGER)
           > CAST(ROUND(cp.competitor_price_cents * (1.0 + cc.delta_pct / 100.0)) AS INTEGER)
        THEN 1 ELSE 0
    END AS p1_overrides_p2,
    CASE
        WHEN CAST(ROUND(cp.competitor_price_cents * (1.0 + cc.delta_pct / 100.0)) AS INTEGER)
           < y2.y2_unit_total_cost_cents
        THEN 1 ELSE 0
    END AS underwater_at_p1,
    CASE
        WHEN cp.competitor_price_cents < y2.y2_unit_total_cost_cents
        THEN 1 ELSE 0
    END AS competitor_below_cost
FROM products p
JOIN y2_econ y2 ON y2.material_id = p.material_id
JOIN competitor_prices cp ON cp.material_id = p.material_id
JOIN margin_constraints mc ON mc.margin_class = p.margin_class
JOIN competitor_constraints cc
  ON cc.margin_class = p.margin_class AND cc.revenue_class = p.revenue_class;
