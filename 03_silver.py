"""
Langkah 3 — Bersihkan dan perkaya data. Ini zona SILVER.

Lima hal yang dikerjakan, urut:

  1. SERAGAMKAN   status "BAYAR " dan " Bayar" jadi "bayar"
  2. GABUNG       ambil harga normal dan harga modal dari katalog produk
  3. HITUNG       total, diskon, laba, lama telat, jam transaksi
  4. BUANG GANDA  satu order_id cuma boleh sekali
  5. TOLAK        yang benar-benar salah atau pending kedaluwarsa (> 1 hari), simpan alasannya

Semua transformasi ditulis dalam SQL. Python cuma menjalankan perintahnya.

Jalankan:  python 03_silver.py
"""

import psycopg2
from connection import create_connection

# 1. Gunakan fungsi connection dari file connection.py Anda
db = create_connection()
if db is None:
    print("Gagal membuka koneksi ke PostgreSQL. Pastikan .env sudah benar.")
    exit()

cursor = db.cursor()

# --- buat tabel bronze/silver di PostgreSQL --------------------------------------
cursor.execute("""
DROP TABLE IF EXISTS silver_orders CASCADE;
CREATE TABLE silver_orders (
    order_id      TEXT PRIMARY KEY,   -- kunci ini yang mencegah data dobel
    customer_id   TEXT,
    product_id    TEXT,
    kategori      TEXT,               -- hasil gabung dengan katalog produk
    jumlah        INTEGER,
    harga_satuan  INTEGER,
    harga_normal  INTEGER,            -- hasil gabung
    total         INTEGER,            -- jumlah x harga_satuan (0 jika pending)
    laba          INTEGER,            -- total dikurangi modal (0 jika pending)
    diskon_persen NUMERIC(4,1),       -- selisih harga jual dan harga normal
    status        TEXT,               -- sudah diseragamkan
    tanggal       DATE,               -- hasil pisah dari waktu_beli
    jam           INTEGER,
    telat_detik   INTEGER
);

DROP TABLE IF EXISTS data_ditolak CASCADE;
CREATE TABLE data_ditolak (
    order_id TEXT,
    alasan   TEXT
);
""")
db.commit()

# =========================================================================
# Langkah 1 dan 2 disatukan dalam satu view: seragamkan lalu gabung katalog
# =========================================================================
cursor.execute("""
DROP VIEW IF EXISTS orders_rapi CASCADE;
CREATE VIEW orders_rapi AS
SELECT
    b.order_id,
    b.customer_id,
    b.product_id,
    LOWER(TRIM(b.status))                      AS status_rapi,   -- "BAYAR " -> "bayar"
    CAST(b.jumlah AS INTEGER)                  AS jumlah,
    CAST(b.harga_satuan AS INTEGER)            AS harga_satuan,
    CAST(b.waktu_beli AS TIMESTAMP)            AS waktu_beli,
    CAST(b.waktu_masuk AS TIMESTAMP)           AS waktu_masuk,
    p.kategori,
    p.harga                                    AS harga_normal,
    p.harga_modal
FROM bronze_orders b
LEFT JOIN dim_products p ON p.product_id = b.product_id;
""")
db.commit()

# =========================================================================
# Langkah 3, 4, 5: hitung kolom turunan, buang ganda, masukkan yang lolos
# =========================================================================
# ATURAN BARU PENDING:
# - total & laba di-set 0 karena belum ada transaksi pembayaran nyata.
# - Menyaring keluar pending yang sudah lewat 1 hari (> 86400 detik).
cursor.execute("""
INSERT INTO silver_orders
SELECT
    order_id,
    customer_id,
    product_id,
    kategori,
    jumlah,
    harga_satuan,
    harga_normal,
    CASE WHEN status_rapi = 'pending' THEN 0 ELSE jumlah * harga_satuan END AS total,
    CASE WHEN status_rapi = 'pending' THEN 0 ELSE jumlah * (harga_satuan - harga_modal) END AS laba,
    ROUND(100.0 * (harga_normal - harga_satuan) / harga_normal, 1) AS diskon_persen,
    status_rapi,
    waktu_beli::DATE                                   AS tanggal,
    CAST(EXTRACT(HOUR FROM waktu_beli) AS INTEGER)     AS jam,
    CAST(EXTRACT(EPOCH FROM (waktu_masuk - waktu_beli)) AS INTEGER) AS telat_detik
FROM orders_rapi
WHERE jumlah > 0
  AND customer_id <> ''
  AND kategori IS NOT NULL
  AND status_rapi IN ('bayar', 'kirim', 'batal', 'pending')
  -- ATURAN: Hanya loloskan pending yang umurnya <= 1 hari (86400 detik)
  AND NOT (status_rapi = 'pending' AND EXTRACT(EPOCH FROM (waktu_masuk - waktu_beli)) > 86400)
ON CONFLICT (order_id) DO NOTHING;
""")

# Memasukkan semua data yang tidak valid atau pending kedaluwarsa ke tabel penolakan
cursor.execute("""
INSERT INTO data_ditolak
SELECT DISTINCT order_id,
       CASE
           WHEN jumlah <= 0        THEN 'jumlah harus lebih dari 0'
           WHEN customer_id = ''   THEN 'customer_id kosong'
           WHEN kategori IS NULL   THEN 'product_id tidak ada di katalog: ' || product_id
           -- ATURAN: Catat alasan untuk order pending yang hangus
           WHEN status_rapi = 'pending' AND EXTRACT(EPOCH FROM (waktu_masuk - waktu_beli)) > 86400 
                                   THEN 'order pending kedaluwarsa (lebih dari 24 jam)'
           ELSE 'status tidak dikenal: ' || status_rapi
       END
FROM orders_rapi
WHERE jumlah <= 0
   OR customer_id = ''
   OR kategori IS NULL
   OR status_rapi NOT IN ('bayar', 'kirim', 'batal', 'pending')
   -- ATURAN: Tangkap pending yang lewat 1 hari di klausa WHERE penolakan
   OR (status_rapi = 'pending' AND EXTRACT(EPOCH FROM (waktu_masuk - waktu_beli)) > 86400)
""")
db.commit()


# --- laporan singkat ------------------------------------------------------
def satu(sql):
    cursor.execute(sql)
    return cursor.fetchone()[0]

bronze = satu("SELECT COUNT(*) FROM bronze_orders")
unik = satu("SELECT COUNT(DISTINCT order_id) FROM bronze_orders")
tolak = satu("SELECT COUNT(*) FROM data_ditolak")
silver = satu("SELECT COUNT(*) FROM silver_orders")
variasi = satu("SELECT COUNT(DISTINCT status) FROM bronze_orders")

print(f"  bronze          : {bronze:>5} baris masuk")
print(f"  cara tulis status: {variasi:>4} variasi, diseragamkan")
print(f"  kiriman ganda   : {bronze - unik:>5} baris")
print(f"  order unik      : {unik:>5} baris")
print(f"  ditolak         : {tolak:>5} baris")
print(f"  silver          : {silver:>5} baris")
print(f"\n  lolos           : {silver / unik:.1%} dari order yang unik")

assert unik - tolak == silver

print("\n  Alasan penolakan:")
cursor.execute("SELECT alasan, COUNT(*) FROM data_ditolak GROUP BY alasan ORDER BY 2 DESC")
for alasan, n in cursor.fetchall():
    print(f"    {n:>3}  {alasan}")

print("\n  Contoh baris silver yang sudah diperkaya:")
kolom = "order_id, kategori, jumlah, harga_satuan, total, laba, diskon_persen, jam"
cursor.execute(f"SELECT {kolom} FROM silver_orders LIMIT 3")
for baris in cursor.fetchall():
    print(f"    {baris}")

# Tutup resource
cursor.close()
db.close()
