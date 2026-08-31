"""
Langkah 6 — Apa yang hilang kalau kita tidak mau menunggu.

Setiap transaksi punya dua waktu:
    waktu_beli  = kapan pembeli menekan tombol bayar
    waktu_masuk = kapan datanya sampai ke sistem kita

Sebagian data datang terlambat. Kalau pipeline hanya menunggu sampai
batas tertentu lalu menutup perhitungan, transaksi yang datang setelah
batas itu tidak ikut dihitung.

Skrip ini menghitung berapa rupiah yang hilang untuk beberapa pilihan
batas tunggu.

Jalankan:  python 06_data_telat.py
"""

import psycopg2
from connection import create_connection

# 1. Gunakan fungsi connection dari file connection.py Anda
db = create_connection()
if db is None:
    print("Gagal membuka koneksi ke PostgreSQL. Pastikan .env sudah benar.")
    exit()

cursor = db.cursor()

# Mengambil total penjualan sebenarnya
cursor.execute("SELECT SUM(total) FROM silver_orders WHERE status <> 'batal';")
res_total = cursor.fetchone()[0]
total = int(res_total) if res_total is not None else 0

print("  Total penjualan sebenarnya: Rp {:,}\n".format(total))
print("  batas tunggu   transaksi hilang   penjualan tercatat      selisih")
print("  " + "-" * 66)

for batas_menit in (1, 5, 15, 30, 60):
    # Menggunakan placeholder %s untuk PostgreSQL menggantikan ?
    cursor.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE telat_detik > %s),
            SUM(total) FILTER (WHERE telat_detik <= %s)
        FROM silver_orders
        WHERE status <> 'batal'
        """,
        (batas_menit * 60, batas_menit * 60),
    )
    
    hilang, tercatat_raw = cursor.fetchone()
    tercatat = int(tercatat_raw) if tercatat_raw is not None else 0

    selisih = total - tercatat
    print(
        f"  {batas_menit:>3} menit      {hilang:>6} transaksi     "
        f"Rp {tercatat:>12,}   Rp {selisih:>10,}"
    )

print("""
  Baca tabel di atas dari kiri ke kanan.

  Makin pendek batas tunggu, makin cepat angkanya keluar, tapi makin
  banyak transaksi yang tidak terhitung. Tidak ada pilihan yang gratis.

  Pertanyaan untuk kamu: untuk dashboard penjualan harian, berapa batas
  tunggu yang kamu pilih? Lalu untuk deteksi penipuan kartu kredit,
  apakah jawabannya sama?

    untuk dashboard harian saya pilih waktu tunggu 60 menit, karena semua penjualan tercatat dan tidak ada selisih
    kalau untuk deteksi penipuan kartu kredit saya akan pakai waktu batas tunggu nya 1 - 5 menit,
    karena jika ada transaksi berkali kali dalam jangka waktu tersebut berarti transaksi tu mencurigakan

""")

# Tutup resource dengan benar
cursor.close()
db.close()
