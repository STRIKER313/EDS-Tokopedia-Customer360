import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from random import Random

from db import connect


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)


def generate(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = Random(24030004)
    with connect() as conn:
        products = [r["product_id"] for r in conn.execute(
            "SELECT product_id FROM products ORDER BY product_id"
        )]
    if not products:
        raise ValueError("Katalog produk masih kosong.")
    featured = rng.sample(products, min(len(products), 90))
    customers = [(f"C{i:03}", f"Pelanggan {i:03}") for i in range(1, 121)]
    orders, items, events = [], [], []
    start = datetime(2026, 1, 1, 8)

    for index in range(1, 601):
        session = f"S{index:04}"
        customer = rng.choice(customers)[0] if index % 5 else ""
        when = start + timedelta(days=rng.randrange(90), minutes=rng.randrange(600))
        choices = rng.sample(featured, min(len(featured), rng.randint(1, 3)))

        for offset, product in enumerate(choices):
            viewed = when + timedelta(minutes=offset * 5)
            events.append((session, customer, product, viewed, "view_product"))
            if rng.random() >= 0.48:
                continue
            events.append((session, customer, product, viewed + timedelta(minutes=1), "add_to_cart"))
            if customer and rng.random() < 0.57:
                order = f"O{len(orders) + 1:04}"
                status = "cancelled" if rng.random() < 0.08 else "completed"
                orders.append((order, customer, session, viewed + timedelta(minutes=3), status))
                items.append((f"I{len(items) + 1:04}", order, product, rng.randint(1, 3),
                              rng.randrange(15_000, 350_001, 5_000)))

    write_csv(folder / "customers.csv", ("customer_id", "customer_name"), customers)
    write_csv(folder / "orders.csv", ("order_id", "customer_id", "session_id", "order_at", "status"), orders)
    write_csv(folder / "order_items.csv", ("item_id", "order_id", "product_id", "quantity", "unit_price"), items)

    with (folder / "events.jsonl").open("w", encoding="utf-8") as file:
        for index, (session, customer, product, when, kind) in enumerate(events, 1):
            row = dict(event_id=f"E{index:05}", session_id=session, customer_id=customer,
                       product_id=product, event_at=when.isoformat(), event_type=kind)
            file.write(json.dumps(row) + "\n")

