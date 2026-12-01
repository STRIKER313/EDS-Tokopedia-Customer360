import argparse
import csv
import hashlib
import json
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from db import connect, initialize
from simulate import generate

SPECS = {
    "reviews": ("review_id", "product_id", "rating", "review_text"),
    "customers": ("customer_id", "customer_name"),
    "orders": ("order_id", "customer_id", "session_id", "order_at", "status"),
    "order_items": ("item_id", "order_id", "product_id", "quantity", "unit_price"),
    "events": ("event_id", "session_id", "product_id", "event_at", "event_type"),
}
REVIEW_COLUMNS = {"text", "rating", "category", "product_name", "product_id",
                  "sold", "shop_id", "product_url"}


def required(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"{key} kosong atau tidak valid")
    return value.strip()


def read_csv(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        missing = set(columns) - set(rows.fieldnames or [])
        if missing:
            raise ValueError(f"{path.name}: kolom tidak tersedia: {', '.join(sorted(missing))}")
        yield from rows


def read_events(path):
    with path.open(encoding="utf-8-sig") as file:
        for line in file:
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("Event harus berupa objek JSON")
                yield row
            except ValueError as error:
                yield {"_error": str(error), "raw": line.rstrip()}


def to_datetime(row, key):
    value = datetime.fromisoformat(required(row, key))
    if value.tzinfo is not None:
        raise ValueError(f"{key} harus menggunakan waktu lokal tanpa offset")
    return value


def insert(conn, table, columns, rows):
    if rows:
        params = ", ".join(["%s"] * len(columns))
        with conn.cursor() as cursor:
            cursor.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({params})", rows)


def normalize(table, row, catalog, customers, sessions, orders, file_hash, line):
    if table == "reviews":
        product = required(row, "product_id")
        attributes = tuple(required(row, key) for key in ("product_name", "category", "shop_id"))
        rating = int(required(row, "rating"))
        if not 1 <= rating <= 5:
            raise ValueError("rating di luar rentang 1–5")
        review = required(row, "text")
        return (f"{file_hash}:{line}", product, rating, review), (product, attributes)

    if table == "customers":
        return (required(row, "customer_id"), required(row, "customer_name")), None

    if table == "orders":
        order = required(row, "order_id")
        customer = required(row, "customer_id")
        session = (row.get("session_id") or "").strip() or None
        status = required(row, "status")
        if customer not in customers or (session is not None and sessions.get(session) != customer):
            raise ValueError("referensi pelanggan atau sesi pesanan tidak cocok")
        if status not in {"completed", "cancelled"}:
            raise ValueError("status pesanan tidak valid")
        return (order, customer, session, to_datetime(row, "order_at"), status), None

    product = required(row, "product_id")
    if product not in catalog:
        raise ValueError("product_id tidak ditemukan di katalog")

    if table == "order_items":
        item = required(row, "item_id")
        order = required(row, "order_id")
        quantity = int(required(row, "quantity"))
        price = Decimal(required(row, "unit_price"))
        if order not in orders:
            raise ValueError("order_id tidak ditemukan")
        if not 0 < quantity <= 2147483647 or not price.is_finite() or not 0 < price < Decimal("999999999999.995"):
            raise ValueError("quantity atau unit_price di luar rentang")
        if price != price.quantize(Decimal("0.01")):
            raise ValueError("unit_price memiliki lebih dari dua angka desimal")
        return (item, order, product, quantity, price), None

    event = required(row, "event_id")
    session = required(row, "session_id")
    customer = row.get("customer_id")
    if customer not in ("", None):
        customer = required(row, "customer_id")
        if customer not in customers:
            raise ValueError("customer_id tidak ditemukan")
    else:
        customer = None
    if session in sessions and sessions[session] != customer:
        raise ValueError("identitas pelanggan pada sesi tidak konsisten")
    kind = required(row, "event_type")
    if kind not in {"view_product", "add_to_cart"}:
        raise ValueError("event_type tidak valid")
    return (event, session, product, to_datetime(row, "event_at"), kind), (session, customer)


def load(conn, table, filename, source, file_hash=""):
    conn.execute("SELECT pg_advisory_xact_lock(24030004)")
    columns = SPECS[table]
    existing = {r[columns[0]]: tuple(r.values()) for r in conn.execute(
        f"SELECT {', '.join(columns)} FROM {table}"
    )}
    catalog = {r["product_id"]: (r["product_name"], r["category"], r["shop_id"])
               for r in conn.execute("SELECT * FROM products")}
    customers = {r["customer_id"] for r in conn.execute("SELECT customer_id FROM customers")}
    sessions = {r["session_id"]: r["customer_id"] for r in conn.execute("SELECT * FROM sessions")}
    orders = {r["order_id"] for r in conn.execute("SELECT order_id FROM orders")}
    rows, products, new_sessions, rejects = [], [], [], []
    duplicates = 0

    for line, row in enumerate(source, 1):
        try:
            if "_error" in row:
                raise ValueError(row["_error"])
            if None in row:
                raise ValueError("jumlah kolom melebihi header")
            values, relation = normalize(table, row, catalog, customers, sessions, orders, file_hash, line)
            if values[0] in existing:
                if values != existing[values[0]]:
                    raise ValueError(f"{columns[0]} sudah dipakai dengan isi berbeda")
                duplicates += 1
                continue
            if table == "reviews":
                product, attrs = relation
                if product not in catalog:
                    catalog[product] = attrs
                    products.append((product, *attrs))
                elif catalog[product] != attrs:
                    raise ValueError("atribut produk berbeda dari katalog")
            if table == "events" and relation[0] not in sessions:
                sessions[relation[0]] = relation[1]
                new_sessions.append(relation)

            existing[values[0]] = values
            rows.append(values)
        except (ValueError, InvalidOperation, OverflowError) as error:
            payload = json.dumps(row, ensure_ascii=True).replace("\\u0000", "")
            rejects.append((line, str(error), payload))

    insert(conn, "products", ("product_id", "product_name", "category", "shop_id"), products)
    insert(conn, "sessions", ("session_id", "customer_id"), new_sessions)
    insert(conn, table, columns, rows)
    origin = "Ulasan publik 2019" if table == "reviews" else "Simulasi"
    batch = conn.execute(
        """INSERT INTO load_batches (filename, origin, accepted, rejected, duplicates)
           VALUES (%s, %s, %s, %s, %s) RETURNING batch_id""",
        (filename, origin, len(rows), len(rejects), duplicates),
    ).fetchone()["batch_id"]
    insert(conn, "load_rejects", ("batch_id", "row_number", "reason", "payload"),
           [(batch, *row) for row in rejects])
    return dict(batch=batch, filename=filename, accepted=len(rows), rejected=len(rejects),
                duplicates=duplicates)


def load_path(table, path):
    path = Path(path)
    if table == "reviews":
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        source = read_csv(path, REVIEW_COLUMNS)
    elif table == "events":
        file_hash, source = "", read_events(path)
    else:
        file_hash = ""
        columns = set(SPECS[table])
        source = read_csv(path, columns)

    with connect() as conn:
        result = load(conn, table, path.name, source, file_hash)
    print(json.dumps(result))


def add_demo_event():
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(24030004)")
        demo = conn.execute(
            """SELECT s.session_id, s.customer_id, f.product_id, max(e.event_at) AS last_event
               FROM funnel_sessions f JOIN sessions s USING (session_id)
               JOIN events e USING (session_id, product_id)
               WHERE NOT f.carted AND s.customer_id IS NOT NULL
               GROUP BY s.session_id, s.customer_id, f.product_id
               ORDER BY s.session_id, f.product_id LIMIT 1"""
        ).fetchone()
        if not demo:
            raise ValueError("Tidak ada sesi teridentifikasi yang masih menunggu event keranjang.")
        row = dict(event_id=f"DEMO-{uuid4().hex[:12]}", session_id=demo["session_id"],
                   customer_id=demo["customer_id"], product_id=demo["product_id"],
                   event_at=(demo["last_event"] + timedelta(seconds=1)).isoformat(),
                   event_type="add_to_cart")
        result = load(conn, "events", "demo-event.jsonl", [row])
    print(json.dumps({"event": row, **result}))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    initial = sub.add_parser("bootstrap")
    initial.add_argument("reviews")
    initial.add_argument("--folder", default="data/simulation")
    loader = sub.add_parser("load")
    loader.add_argument("table", choices=SPECS)
    loader.add_argument("path")
    sub.add_parser("demo-event")
    args = parser.parse_args()

    if args.command == "init":
        initialize()
    elif args.command == "load":
        load_path(args.table, args.path)
    elif args.command == "demo-event":
        add_demo_event()
    else:
        initialize()
        load_path("reviews", args.reviews)
        folder = Path(args.folder)
        generate(folder)
        for table, name in (("customers", "customers.csv"), ("events", "events.jsonl"),
                            ("orders", "orders.csv"), ("order_items", "order_items.csv")):
            load_path(table, folder / name)


if __name__ == "__main__":
    main()

