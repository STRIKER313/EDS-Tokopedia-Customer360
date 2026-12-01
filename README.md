# Tokopedia Customer 360

Prototipe Enterprise Data System untuk menyatukan ulasan publik Tokopedia 2019 dengan transaksi dan aktivitas belanja simulasi Januari–Maret 2026. Python memuat dan memvalidasi data, PostgreSQL menyimpan data dan menghitung indikator, dan Streamlit menampilkan hasilnya lewat browser.

## Menyiapkan proyek di Windows

### 1. Unduh proyek dan cek prasyarat

Buka [repositori GitHub](https://github.com/STRIKER313/EDS-Tokopedia-Customer360), pilih **Code → Download ZIP**, lalu ekstrak. Buka PowerShell di folder hasil ekstrak yang berisi `README.md`, `requirements.txt`, dan `app.py`.

Gunakan Python 3.12 dan PostgreSQL 16. PostgreSQL harus berjalan, dan akun adminnya harus bisa membuat role dan database. Koneksi internet diperlukan untuk menginstal dependensi Python dan mengunduh dataset.

```powershell
py -3.12 --version
psql --version
pg_isready -h localhost -p 5432
```

Lanjutkan jika Python menampilkan `3.12.x` dan `pg_isready` menunjukkan `accepting connections`. Jika `py` gagal menemukan Python 3.12 padahal sudah terpasang, gunakan path lengkap `python.exe` seperti pada langkah 2. Jika `psql` atau `pg_isready` tidak dikenali, tambahkan folder `bin` PostgreSQL 16 ke `PATH`, lalu buka ulang PowerShell. Jika PostgreSQL memakai port lain, gunakan port tersebut pada semua perintah dan konfigurasi koneksi di bawah.

### 2. Instal dependensi Python

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
```

Jika perlu memakai path lengkap Python, ganti baris pertama dengan `& "C:\path\ke\Python312\python.exe" -m venv .venv` dan sesuaikan path dengan lokasi instalasi. Lanjutkan setelah dependensi berhasil terpasang.

### 3. Buat database dan akun proyek

Masuk ke PostgreSQL dari PowerShell. Masukkan kata sandi akun admin saat diminta.

```powershell
psql -h localhost -p 5432 -U postgres -d postgres
```

Jalankan blok berikut di konsol `psql` untuk setup awal. Setiap perintah `\password` meminta kata sandi baru untuk role terkait. Jika role atau database sudah ada dari setup sebelumnya, buat hanya objek yang masih belum ada dan pastikan `eds_writer` adalah pemilik database proyek.

```sql
CREATE ROLE eds_writer LOGIN;
\password eds_writer
CREATE ROLE eds_reader LOGIN;
\password eds_reader
CREATE DATABASE s5_db_eds_tokopedia OWNER eds_writer;
\q
```

Kembali ke PowerShell yang sama, lalu ganti `GANTI_PASSWORD_WRITER` dan `GANTI_PASSWORD_READER` dengan kata sandi masing-masing role. Contoh ini memakai kata sandi yang tersusun dari huruf dan angka. Untuk kata sandi yang mengandung spasi atau karakter yang perlu di-escape, ikuti format kutipan connection string PostgreSQL atau gunakan file `pgpass`. Simpan kredensial di komputer masing-masing.

```powershell
$env:EDS_WRITE_DSN = "host=localhost port=5432 dbname=s5_db_eds_tokopedia user=eds_writer password=GANTI_PASSWORD_WRITER"
$env:EDS_READ_DSN = "host=localhost port=5432 dbname=s5_db_eds_tokopedia user=eds_reader password=GANTI_PASSWORD_READER"
```

### 4. Unduh dataset dan jalankan ETL

```powershell
New-Item -ItemType Directory -Force data | Out-Null
$csv = "data/tokopedia-product-reviews-2019.csv"
curl.exe -fL "https://huggingface.co/datasets/farhamu/tokopedia-product-reviews-2019/resolve/116250c/tokopedia-product-reviews-2019.csv" -o $csv
```

Jika pengunduhan lewat terminal gagal, unduh CSV dari [halaman file revisi 116250c](https://huggingface.co/datasets/farhamu/tokopedia-product-reviews-2019/blob/116250c/tokopedia-product-reviews-2019.csv) dan simpan sebagai `data/tokopedia-product-reviews-2019.csv`. Jika sudah punya CSV dari revisi tersebut, langsung simpan di lokasi yang sama. Informasi sumber dan lisensi tersedia di [Tokopedia Product Reviews 2019](https://huggingface.co/datasets/farhamu/tokopedia-product-reviews-2019).

Pastikan CSV sudah terunduh lengkap sebelum menjalankan `bootstrap`. Perintah ini membuat skema, memuat ulasan, lalu membuat dan memuat data simulasi. Simpan CSV asli karena setiap ulasan dilacak lewat hash file dan posisi rekornya.

```powershell
& $python etl.py bootstrap $csv
```

Jika berhasil, terminal menampilkan lima ringkasan pemuatan untuk ulasan, pelanggan, event, pesanan, dan item pesanan. Jika muncul traceback, perbaiki penyebabnya sebelum menjalankan dashboard.

### 5. Beri akses baca dan buka dashboard

```powershell
psql -v ON_ERROR_STOP=1 -d "$env:EDS_WRITE_DSN" -f access.sql
```

Setelah perintah menghasilkan `GRANT` tanpa error, uji koneksi akun pembaca. Kueri berikut seharusnya menampilkan jumlah profil lebih dari nol.

```powershell
psql -v ON_ERROR_STOP=1 -d "$env:EDS_READ_DSN" -c "SELECT count(*) AS jumlah_profil FROM eds.customer_360;"
```

```powershell
$env:EDS_WRITE_DSN = $null
& $python -m streamlit run app.py
```

Buka [dashboard lokal](http://localhost:8501) atau gunakan `Local URL` yang ditampilkan Streamlit. Cek bahwa **Customer 360** menampilkan pilihan pelanggan dan **Kualitas Data** menampilkan riwayat pemuatan. Jika dashboard gagal menampilkan data, jalankan kembali kueri uji akun pembaca untuk mengecek koneksi dan hak akses.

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

Untuk menjalankan validasi sambil dashboard tetap terbuka, buka PowerShell kedua di folder proyek dan set kembali `EDS_WRITE_DSN` seperti pada langkah 3. Jalankan ulang `bootstrap` dengan CSV yang sama.

```powershell
& .\.venv\Scripts\python.exe etl.py bootstrap data/tokopedia-product-reviews-2019.csv
```

Di tab **Kualitas Data**, cek lima batch terbaru dari pengulangan. Masing-masing seharusnya mencatat `accepted = 0`. Baris yang sudah pernah dimuat tercatat sebagai `duplicates`. Baris dengan atribut katalog bertentangan atau nilai yang tidak valid tetap bisa tercatat sebagai `rejected`.

Untuk membandingkan Customer 360 dengan transaksi dasar, masuk ke `psql` dengan akun writer dari PowerShell kedua.

```powershell
psql -d "$env:EDS_WRITE_DSN"
```

Jalankan kueri berikut di konsol `psql`. Cocokkan jumlah pesanan selesai dan total belanja dengan profil pelanggan di dashboard. Keluar dengan `\q` setelah selesai.

```sql
SELECT o.customer_id, count(DISTINCT o.order_id) AS pesanan,
       coalesce(sum(i.quantity * i.unit_price), 0) AS total_belanja
FROM eds.orders o LEFT JOIN eds.order_items i USING (order_id)
WHERE o.status = 'completed'
  AND o.order_at >= '2026-01-01' AND o.order_at < '2026-04-01'
GROUP BY o.customer_id
ORDER BY pesanan DESC, o.customer_id;
```

Untuk demo pembaruan, buka tab **Kualitas Data** dan catat total event. Di PowerShell kedua yang sudah memiliki `EDS_WRITE_DSN`, jalankan perintah berikut.

```powershell
& .\.venv\Scripts\python.exe etl.py demo-event
```

Perintah mengambil sesi yang sudah melihat produk dan memasukkan event keranjang lewat jalur validasi yang sama dengan pemuatan JSONL. Cek kenaikan jumlah event, batch terbaru, dan waktu yang tampil saat event diterima. Panel terkait diperbarui setiap dua detik. Pilih pelanggan atau filter produk dari keluaran perintah untuk memeriksa perubahan aktivitasnya.

Untuk memuat JSONL sendiri, jalankan `& .\.venv\Scripts\python.exe etl.py load events path-ke-file.jsonl`. Event menerima `event_id`, `session_id`, `customer_id` opsional, `product_id`, `event_at` dalam format ISO 8601 tanpa offset, serta `event_type` (`view_product` atau `add_to_cart`). Pembelian masuk melalui pasangan CSV pesanan dan item. Muat pelanggan, clickstream, pesanan, lalu item agar referensinya tersedia.

## Tata kelola

Data owner adalah koordinator analitik, sedangkan data steward mengelola pemuatan dan penolakan. Dashboard memakai akun baca dan hanya menampilkan alasan penolakan. Payload yang ditolak tersedia bagi pengelola pipeline. Waktu pemuatan, nama sumber, asal data, serta jumlah baris baru, duplikat dan ditolak dicatat per batch.

Untuk siklus proyek ini, simpan CSV asli, masukan simulasi dan metadata sampai penilaian serta replikasi selesai. Setelah itu data steward dapat menghapus database demo beserta salinan sementara. Penghapusan mengikuti kebijakan tersebut secara manual.
