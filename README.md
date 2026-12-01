# Tokopedia Customer 360

Prototipe Enterprise Data System untuk menyatukan ulasan publik Tokopedia 2019 dengan transaksi dan aktivitas belanja simulasi Januari–Maret 2026. Python memuat dan memvalidasi data, PostgreSQL menyimpan data dan menghitung indikator, Streamlit menyajikannya lewat browser.

## Menyiapkan proyek di Windows

Gunakan Python 3.12 dan PostgreSQL 16. Buka PowerShell di folder proyek. Pastikan `psql` ada di PATH dan server PostgreSQL aktif.

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
psql -h localhost -U postgres -d postgres
```

Di konsol PostgreSQL, buat database dan dua akun khusus proyek. Perintah `\password` meminta kata sandi secara interaktif.

```sql
CREATE ROLE eds_writer LOGIN;
\password eds_writer
CREATE ROLE eds_reader LOGIN;
\password eds_reader
CREATE DATABASE s5_db_eds_tokopedia OWNER eds_writer;
\q
```

Siapkan variabel koneksi di PowerShell. Gunakan kata sandi masing-masing akun. Untuk kata sandi dengan spasi atau tanda khusus, ikuti format connection string PostgreSQL atau gunakan file pgpass.

```powershell
$env:EDS_WRITE_DSN = "host=localhost port=5432 dbname=s5_db_eds_tokopedia user=eds_writer password=GANTI_PASSWORD_WRITER"
$env:EDS_READ_DSN = "host=localhost port=5432 dbname=s5_db_eds_tokopedia user=eds_reader password=GANTI_PASSWORD_READER"
New-Item -ItemType Directory -Force data | Out-Null
curl.exe -fL "https://huggingface.co/datasets/farhamu/tokopedia-product-reviews-2019/resolve/116250c/tokopedia-product-reviews-2019.csv" -o data/tokopedia-product-reviews-2019.csv
& $python etl.py bootstrap data/tokopedia-product-reviews-2019.csv
```

Jika CSV sudah tersedia di folder `data`, lewati perintah unduh. Sumber data dan lisensi tersedia di [Tokopedia Product Reviews 2019](https://huggingface.co/datasets/farhamu/tokopedia-product-reviews-2019). Pipeline menyimpan file CSV sumber sebagai arsip input. Setiap baris ulasan dilacak lewat hash file dan posisi rekornya.

Setelah bootstrap, gunakan akun writer untuk memberikan akses baca minimum ke dashboard.

```powershell
psql -v ON_ERROR_STOP=1 -f access.sql -d "$env:EDS_WRITE_DSN"
$env:EDS_WRITE_DSN = $null
& $python -m streamlit run app.py
```

Buka [dashboard lokal](http://localhost:8501). Untuk terminal yang menjalankan ETL, atur kembali `EDS_WRITE_DSN` secara terpisah. Simpan kredensial di lingkungan lokal.

## Alur data dan interpretasi indikator

| Masukan | Format | Relasi |
|---|---|---|
| Ulasan publik Tokopedia | CSV | `product_id` menghubungkan ulasan ke katalog |
| Transaksi simulasi | CSV pelanggan, pesanan, dan item | `customer_id`, `order_id`, `product_id`, dan `session_id` |
| Clickstream simulasi | JSON Lines | `session_id`, `customer_id` opsional, dan `product_id` |

Generator memakai seed 24030004 dan katalog yang diurutkan. Jalankan dua kali dengan CSV sumber yang sama untuk menghasilkan file simulasi yang sama dan menguji pemuatan ulang. Ulasan yang tampil pada profil berasal dari produk yang dibeli pelanggan simulasi.

Tanggal acuan RFM adalah 1 April 2026. Recency adalah selisih hari sejak pesanan selesai terakhir. Frequency menghitung pesanan selesai. Monetary menjumlahkan kuantitas × harga satuan dari pesanan selesai. Segmen dihitung dengan urutan aturan berikut.

| Kondisi | Segmen |
|---|---|
| Belum ada pesanan selesai | Belum bertransaksi |
| Recency lebih dari 45 hari | Lama tidak membeli |
| Minimal 3 pesanan selesai dan belanja minimal Rp500.000 | Pelanggan loyal |
| Minimal 2 pesanan selesai | Pembeli berulang |
| Satu pesanan selesai | Pembeli satu kali |

Funnel menghitung sesi unik yang melihat produk, menambahkan produk yang sama ke keranjang setelah melihatnya, lalu menyelesaikan transaksi untuk produk tersebut setelah penambahan. Pembatalan dikeluarkan dari tahap pembelian. Rating rendah mencakup bintang 1 dan 2.

## Validasi dan demo

Jalankan `bootstrap` lagi dengan file yang sama. Di tab Kualitas Data, cek kolom `accepted`, `rejected`, dan `duplicates`. Batch kedua seharusnya menerima nol baris baru. Baris yang gagal karena atribut katalog bertentangan atau nilai tidak valid tetap tercatat sebagai penolakan.

Untuk membandingkan Customer 360 dengan transaksi dasar, jalankan kueri ini melalui psql dengan akun writer.

```sql
SELECT o.customer_id, count(DISTINCT o.order_id) AS pesanan,
       coalesce(sum(i.quantity * i.unit_price), 0) AS total_belanja
FROM eds.orders o LEFT JOIN eds.order_items i USING (order_id)
WHERE o.status = 'completed'
  AND o.order_at >= '2026-01-01' AND o.order_at < '2026-04-01'
GROUP BY o.customer_id
ORDER BY pesanan DESC, o.customer_id;
```

Untuk demo pembaruan, buka tab Kualitas Data dan catat total event. Di PowerShell lain yang punya `EDS_WRITE_DSN`, jalankan perintah ini.

```powershell
& .\.venv\Scripts\python.exe etl.py demo-event
```

Perintah mengambil sesi yang sudah melihat produk dan memasukkan event keranjang lewat jalur validasi yang sama dengan pemuatan JSONL. Cek kenaikan jumlah event, batch terbaru, dan waktu yang tampil saat event diterima. Panel terkait diperbarui setiap dua detik. Pilih pelanggan atau filter produk dari keluaran perintah untuk memeriksa perubahan aktivitasnya.

Untuk memuat JSONL sendiri, gunakan `etl.py load events path-ke-file.jsonl`. Event menerima `event_id`, `session_id`, `customer_id` opsional, `product_id`, `event_at` ISO 8601 tanpa offset, dan `event_type` (`view_product` atau `add_to_cart`). Pembelian masuk melalui pasangan CSV pesanan dan item. Muat pelanggan, clickstream, pesanan, lalu item agar referensinya tersedia.

## Tata kelola

Data owner adalah koordinator analitik, sedangkan data steward mengelola pemuatan dan penolakan. Dashboard memakai akun baca dan hanya menampilkan alasan penolakan. Payload yang ditolak tersedia bagi pengelola pipeline. Waktu pemuatan, nama sumber, asal data, serta jumlah baris baru, duplikat dan ditolak dicatat per batch.

Untuk siklus proyek ini, simpan CSV asli, masukan simulasi dan metadata sampai penilaian serta replikasi selesai. Setelah itu data steward dapat menghapus database demo beserta salinan sementara. Penghapusan mengikuti kebijakan tersebut secara manual.

