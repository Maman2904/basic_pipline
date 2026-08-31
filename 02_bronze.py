import csv
from pathlib import Path
import psycopg2
from connection import create_connection

DATA = Path("data")

# 1. Gunakan fungsi connection dari file connection.py Anda
db = create_connection()
if db is None:
    print("Gagal membuka koneksi ke PostgreSQL. Pastikan .env sudah benar.")
    exit()

cursor = db.cursor()

# --- buat tabel bronze di PostgreSQL --------------------------------------
# Catatan: PostgreSQL menggunakan tanda kutip satu untuk string literal dan tidak mendukung executescript.
# Kita gunakan cursor.execute() untuk mengeksekusi query.
cursor.execute("""
DROP TABLE IF EXISTS bronze_orders CASCADE;
CREATE TABLE bronze_orders (
    order_id     TEXT,
    customer_id  TEXT,
    product_id   TEXT,
    jumlah       TEXT,      -- sengaja TEXT: bronze menerima apa adanya
    harga_satuan TEXT,
    status       TEXT,
    waktu_beli   TEXT,
    waktu_masuk  TEXT
);

DROP TABLE IF EXISTS dim_products CASCADE;
CREATE TABLE dim_products (
    product_id  TEXT PRIMARY KEY,
    nama        TEXT,
    kategori    TEXT,
    harga       INTEGER,
    harga_modal INTEGER
);

DROP TABLE IF EXISTS dim_customers CASCADE;
CREATE TABLE dim_customers (
    customer_id TEXT PRIMARY KEY,
    kota        TEXT
);
""")
db.commit() # Lakukan commit setelah membuat tabel


def muat(nama_file, tabel, jumlah_kolom):
    with (DATA / nama_file).open(encoding="utf-8") as f:
        pembaca = csv.reader(f)
        next(pembaca)                                   # lewati baris header
        baris = list(pembaca)
        
    # Perubahan penting: PostgreSQL menggunakan '%s' sebagai placeholder, bukan '?'
    placeholder = ",".join(["%s"] * jumlah_kolom)
    
    try:
        # Gunakan cursor.executemany untuk batch insert di psycopg2
        cursor.executemany(f"INSERT INTO {tabel} VALUES ({placeholder})", baris)
        db.commit()
        print(f"  {tabel:16s} {len(baris):>5} baris masuk")
    except (Exception, psycopg2.Error) as error:
        print(f"Gagal memuat data ke tabel {tabel}:", error)
        db.rollback() # Rollback jika transaksi gagal


# Jalankan fungsi muat data
muat("orders.csv", "bronze_orders", 8)
muat("products.csv", "dim_products", 5)
muat("customers.csv", "dim_customers", 2)

# Tutup cursor dan koneksi dengan benar
cursor.close()
db.close()
print("\nSelesai. Buka PostgreSQL pakai DBeaver kalau mau lihat isinya.")
