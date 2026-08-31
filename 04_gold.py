"""
Langkah 4 — Hitung angka yang dibaca bisnis. Ini zona GOLD.

Tiga tabel, tiga pertanyaan yang berbeda:

  gold_kategori       kategori mana yang paling untung?
  gold_per_jam        jam berapa toko paling ramai?
  gold_produk         produk mana yang paling laku, dan seberapa dominan?

Yang batal tidak dihitung sebagai penjualan.

Di sini kita mulai pakai window function (SUM OVER, RANK OVER). Bedanya
dengan GROUP BY biasa: hasilnya tetap satu baris per kelompok, tapi bisa
melihat baris lain untuk menghitung kumulatif dan peringkat.

Jalankan:  python 04_gold.py
"""

import psycopg2
from connection import create_connection

# 1. Gunakan fungsi connection dari file connection.py Anda
db = create_connection()
if db is None:
    print("Gagal membuka koneksi ke PostgreSQL. Pastikan .env sudah benar.")
    exit()

cursor = db.cursor()

cursor.execute("""
DROP TABLE IF EXISTS gold_kategori CASCADE;
DROP TABLE IF EXISTS gold_per_jam CASCADE;
DROP TABLE IF EXISTS gold_produk CASCADE;
DROP TABLE IF EXISTS gold_per_jam_status CASCADE;
""")
db.commit()
# =========================================================================
# 1. Ringkasan per kategori, lengkap dengan margin dan kontribusi
# =========================================================================
cursor.execute("""
CREATE TABLE gold_kategori AS
SELECT
    kategori,
    COUNT(*)                                  AS jumlah_order,
    SUM(jumlah)                               AS unit_terjual,
    SUM(total)                                AS penjualan,
    SUM(laba)                                 AS laba,
    ROUND(100.0 * SUM(laba) / NULLIF(SUM(total), 0), 1)::NUMERIC(4,1) AS margin_persen,
    ROUND(AVG(diskon_persen), 1)::NUMERIC(4,1) AS rata_diskon,
    -- kontribusi terhadap penjualan seluruh toko
    ROUND(100.0 * SUM(total) / SUM(SUM(total)) OVER (), 1)::NUMERIC(4,1) AS kontribusi_persen
FROM silver_orders
WHERE status <> 'batal'
GROUP BY kategori
ORDER BY penjualan DESC;
""")

# =========================================================================
# 2. Penjualan per jam, dengan total berjalan
# =========================================================================
cursor.execute("""
CREATE TABLE gold_per_jam AS
SELECT
    jam,
    COUNT(*)     AS jumlah_order,
    SUM(total)   AS penjualan,
    -- total berjalan dari jam paling pagi sampai jam ini
    SUM(SUM(total)) OVER (ORDER BY jam)::BIGINT AS penjualan_kumulatif
FROM silver_orders
WHERE status <> 'batal'
GROUP BY jam
ORDER BY jam;
""")

# =========================================================================
# 3. Peringkat produk
# =========================================================================
cursor.execute("""
CREATE TABLE gold_produk AS
SELECT
    RANK() OVER (ORDER BY SUM(o.total) DESC)::INT AS peringkat,
    p.nama,
    p.kategori,
    SUM(o.jumlah) AS unit_terjual,
    SUM(o.total)  AS penjualan,
    SUM(o.laba)   AS laba
FROM silver_orders o
JOIN dim_products p ON p.product_id = o.product_id
WHERE o.status <> 'batal'
GROUP BY p.product_id, p.nama, p.kategori
ORDER BY peringkat;
""")

# =========================================================================
# 4. TAMBAHAN: Penjualan per jam atau per status transaksi
# =========================================================================
cursor.execute("""
CREATE TABLE gold_per_jam_status AS
SELECT
    jam,
    status,
    COUNT(*)     AS jumlah_order,
    SUM(jumlah)  AS unit_terjual,
    SUM(total)   AS penjualan,
    SUM(laba)    AS laba
FROM silver_orders
WHERE status <> 'batal'
GROUP BY jam, status
ORDER BY jam, status;
""")


db.commit()

# --- Cetak jumlah baris terproses ---
tabel_list = ("gold_kategori", "gold_per_jam", "gold_produk", "gold_per_jam_status")
for tabel in tabel_list:
    cursor.execute(f"SELECT COUNT(*) FROM {tabel};")
    n = cursor.fetchone()[0]
    print(f"  {tabel:20s} {n:>3} baris")

# Pemeriksaan cepat: total dari tiga sudut pandang harus sama (kategori, jam, produk).
def ambil_total(tabel):
    cursor.execute(f"SELECT SUM(penjualan) FROM {tabel};")
    res = cursor.fetchone()[0]
    return int(res) if res is not None else 0

a = ambil_total("gold_kategori")
b = ambil_total("gold_per_jam")
c = ambil_total("gold_produk")

assert a == b == c, f"total dari tiga tabel gold harus sama (A={a}, B={b}, C={c})"
print(f"\n  Total dari tiga tabel cocok: Rp {a:,}")

# Pastikan menutup resource dengan benar
cursor.close()
db.close()
