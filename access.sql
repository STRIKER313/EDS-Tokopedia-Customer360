GRANT USAGE ON SCHEMA eds TO eds_reader;
GRANT SELECT ON eds.products, eds.reviews, eds.sessions, eds.events,
    eds.orders, eds.order_items, eds.load_batches, eds.product_ratings,
    eds.order_totals, eds.customer_360, eds.funnel_sessions TO eds_reader;
GRANT SELECT (reject_id, batch_id, row_number, reason) ON eds.load_rejects TO eds_reader;

