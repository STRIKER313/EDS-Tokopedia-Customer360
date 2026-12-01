from datetime import datetime, timedelta, timezone

import streamlit as st

from db import query

st.set_page_config(page_title="Tokopedia Customer 360", page_icon="📊", layout="wide")


def money(value):
    return "Rp" + f"{value:,.0f}".replace(",", ".")


def show_table(rows):
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info("Belum ada data untuk pilihan ini.")


@st.fragment(run_every="2s")
def customers():
    rows = query("SELECT * FROM customer_360 ORDER BY customer_id")
    if not rows:
        st.info("Muat data pelanggan untuk membuka profil.")
        return
    segments = sorted({row["segment"] for row in rows})
    segment = st.selectbox("Segmen", ["Semua segmen", *segments])
    candidates = [row for row in rows if segment == "Semua segmen" or row["segment"] == segment]
    by_id = {row["customer_id"]: row for row in candidates}
    selected = st.selectbox("Pelanggan", list(by_id),
                            format_func=lambda key: f"{key} · {by_id[key]['customer_name']}")
    row = by_id[selected]
    st.caption(row["segment"])
    a, b, c, d = st.columns(4)
    a.metric("Total belanja", money(row["monetary"]))
    b.metric("Pesanan selesai", row["frequency"])
    c.metric("Hari sejak pembelian", row["recency"] if row["recency"] is not None else "—")
    d.metric("Sesi / event", f"{row['sessions']} / {row['events']}")
    st.caption("Tanggal acuan RFM 1 April 2026")
    st.subheader("Riwayat pesanan")
    show_table(query(
        """SELECT order_id AS "Pesanan", order_at AS "Waktu", status AS "Status",
                  total AS "Nilai (Rp)"
           FROM order_totals WHERE customer_id = %s ORDER BY order_at DESC""", (selected,)
    ))
    st.subheader("Produk yang dibeli")
    show_table(query(
        """SELECT o.order_id AS "Pesanan", p.product_name AS "Produk",
                  i.quantity AS "Kuantitas", i.unit_price AS "Harga satuan (Rp)",
                  r.avg_rating AS "Rating publik", r.review_count AS "Jumlah ulasan publik"
           FROM orders o JOIN order_items i USING (order_id) JOIN products p USING (product_id)
           LEFT JOIN product_ratings r USING (product_id)
           WHERE o.customer_id = %s AND o.status = 'completed' ORDER BY o.order_at DESC""", (selected,)
    ))
    st.subheader("Aktivitas terbaru")
    show_table(query(
        """SELECT e.session_id AS "Sesi", e.event_at AS "Waktu", e.event_type AS "Aktivitas",
                  p.product_name AS "Produk"
           FROM events e JOIN sessions s USING (session_id) JOIN products p USING (product_id)
           WHERE s.customer_id = %s ORDER BY e.event_at DESC LIMIT 50""", (selected,)
    ))


def product_options(key):
    categories = [r["category"] for r in query("SELECT DISTINCT category FROM products ORDER BY category")]
    category = st.selectbox("Kategori", ["Semua kategori", *categories], key=key)
    rows = query(
        """SELECT product_id, product_name FROM products
           WHERE (%s OR category = %s) ORDER BY product_name, product_id""",
        (category == "Semua kategori", category),
    )
    return {row["product_id"]: f"{row['product_name']} · {row['product_id']}" for row in rows}


@st.fragment(run_every="2s")
def funnel():
    products = product_options("funnel_category")
    selected = st.selectbox("Produk", ["", *products],
                            format_func=lambda key: products.get(key, "Semua produk di kategori ini"))
    row = query(
        """SELECT count(DISTINCT f.session_id) AS viewed,
                  count(DISTINCT f.session_id) FILTER (WHERE f.carted) AS carted,
                  count(DISTINCT f.session_id) FILTER (WHERE f.purchased) AS purchased
           FROM funnel_sessions f JOIN products p USING (product_id)
           WHERE (NOT %s OR f.product_id = %s) AND (NOT %s OR p.category = %s)""",
        (bool(selected), selected, st.session_state.funnel_category != "Semua kategori",
         st.session_state.funnel_category),
    )[0]
    viewed, carted, purchased = (row[key] for key in ("viewed", "carted", "purchased"))
    a, b, c, d = st.columns(4)
    a.metric("Melihat produk", viewed)
    b.metric("Masuk keranjang", carted)
    c.metric("Sampai pembelian", purchased)
    d.metric("Konversi pembelian", f"{100 * purchased / viewed:.1f}%" if viewed else "—")
    if viewed:
        st.progress(carted / viewed, text=f"Melihat → keranjang · {100 * carted / viewed:.1f}%")
    if carted:
        st.progress(purchased / carted, text=f"Keranjang → membeli · {100 * purchased / carted:.1f}%")
    st.caption("Sesi unik dihitung berdasarkan urutan aktivitas untuk produk yang sama. Sesi anonim ikut dihitung.")


def reviews():
    products = product_options("reviews_category")
    if not products:
        st.info("Muat data ulasan untuk membentuk katalog.")
        return
    selected = st.selectbox("Produk", list(products), format_func=products.get)
    rows = query("SELECT * FROM product_ratings WHERE product_id = %s", (selected,))
    if not rows:
        return
    row = rows[0]
    a, b, c = st.columns(3)
    a.metric("Jumlah ulasan", row["review_count"])
    b.metric("Rata-rata rating", f"{row['avg_rating']:.2f} / 5")
    c.metric("Rating 1–2", f"{row['low_pct']:.1f}%")
    st.bar_chart(query(
        """SELECT s.rating AS "Bintang", count(r.review_id) AS "Ulasan"
           FROM generate_series(1, 5) AS s(rating)
           LEFT JOIN reviews r ON r.rating = s.rating AND r.product_id = %s
           GROUP BY s.rating ORDER BY s.rating""", (selected,)
    ), x="Bintang", y="Ulasan")
    keyword = st.text_input("Cari teks ulasan")
    show_table(query(
        """SELECT rating AS "Rating", review_text AS "Isi ulasan"
           FROM reviews WHERE product_id = %s AND strpos(lower(review_text), lower(%s)) > 0
           ORDER BY review_id LIMIT 100""", (selected, keyword.strip())
    ))
    st.caption("Menampilkan hingga 100 ulasan publik dari dataset Tokopedia 2019.")


@st.fragment(run_every="2s")
def quality():
    row = query(
        """SELECT count(*) AS total, max(received_at) AS latest FROM events"""
    )[0]
    a, b = st.columns(2)
    a.metric("Total event", row["total"])
    latest = row["latest"]
    b.metric("Event terakhir (WIB)", latest.astimezone(WIB).strftime("%d %b %H:%M:%S") if latest else "—")
    demo = query(
        """SELECT event_id, received_at FROM events WHERE event_id LIKE 'DEMO-%'
           ORDER BY received_at DESC LIMIT 1"""
    )
    if demo:
        event = demo[0]
        if st.session_state.get("last_seen_demo") != event["event_id"]:
            st.session_state.last_seen_demo = event["event_id"]
            st.session_state.demo_latency = max((datetime.now(WIB) - event["received_at"]).total_seconds(), 0)
        st.caption(f"{event['event_id']} · terdeteksi panel setelah {st.session_state.demo_latency:.2f} detik")
    st.subheader("Riwayat pemuatan")
    show_table(query(
        """SELECT batch_id, filename, origin, loaded_at AT TIME ZONE 'Asia/Jakarta' AS loaded_at_wib,
                  accepted, rejected, duplicates FROM load_batches ORDER BY batch_id DESC LIMIT 25"""
    ))
    st.subheader("Baris ditolak")
    show_table(query(
        """SELECT b.filename, r.row_number, r.reason FROM load_rejects r
           JOIN load_batches b USING (batch_id) ORDER BY r.reject_id DESC LIMIT 100"""
    ))


WIB = timezone(timedelta(hours=7))
st.title("Tokopedia Customer 360")
st.caption("Ulasan publik Tokopedia 2019 · transaksi dan aktivitas simulasi Januari–Maret 2026")
page = st.segmented_control("Tampilan", ["Customer 360", "Funnel Belanja", "Ulasan Produk", "Kualitas Data"],
                            default="Customer 360", label_visibility="collapsed")
try:
    if page == "Customer 360":
        customers()
    elif page == "Funnel Belanja":
        funnel()
    elif page == "Ulasan Produk":
        reviews()
    elif page == "Kualitas Data":
        quality()
except Exception as error:
    st.error(f"Data belum bisa ditampilkan. Periksa konfigurasi database dan jalankan ETL. {type(error).__name__}")


