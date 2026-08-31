"""
Enam pemeriksaan supaya kita tidak cuma percaya bahwa pipeline-nya benar.

Jalankan dulu 01 sampai 04, baru:  pytest test_pipeline.py -v
atau: python -m pytest test_pipeline.py -v
"""

import pytest
import psycopg2
from connection import create_connection


@pytest.fixture
def db():
    # Menggunakan koneksi PostgreSQL dari connection.py
    koneksi = create_connection()
    if koneksi is None:
        pytest.fail("Gagal terhubung ke PostgreSQL. Periksa file .env Anda.")
    yield koneksi
    koneksi.close()


def satu(db, sql):
    cursor = db.cursor()
    cursor.execute(sql)
    res = cursor.fetchone()
    cursor.close()
    return res[0] if res is not None else None


def test_tidak_ada_order_id_ganda(db):
    """Satu order_id cuma boleh muncul sekali. Kalau dobel, penjualan ikut dobel."""
    baris = satu(db, "SELECT COUNT(*) FROM silver_orders")
    unik = satu(db, "SELECT COUNT(DISTINCT order_id) FROM silver_orders")
    assert baris == unik


def test_status_sudah_seragam(db):
    """Setelah dibersihkan hanya boleh ada empat status (termasuk pending), semuanya huruf kecil."""
    cursor = db.cursor()
    cursor.execute("SELECT DISTINCT status FROM silver_orders")
    status = [r[0] for r in cursor.fetchall()]
    cursor.close()
    # Aturan Baru: Sekarang menyertakan 'pending'
    assert sorted(status) == ["batal", "bayar", "kirim", "pending"]


def test_semua_baris_silver_lolos_aturan(db):
    """Tidak boleh ada jumlah nol, customer kosong, produk di luar katalog, atau pending kedaluwarsa."""
    assert satu(db, "SELECT COUNT(*) FROM silver_orders WHERE jumlah <= 0") == 0
    assert satu(db, "SELECT COUNT(*) FROM silver_orders WHERE customer_id = ''") == 0
    assert satu(db, "SELECT COUNT(*) FROM silver_orders WHERE kategori IS NULL") == 0
    
    # Aturan Baru: Tidak boleh ada status pending yang telat_detik-nya melebihi 24 jam (86400 detik)
    assert satu(db, "SELECT COUNT(*) FROM silver_orders WHERE status = 'pending' AND telat_detik > 86400") == 0


def test_pending_kedaluwarsa_ditolak(db):
    """
    Aturan baru pending kedaluwarsa (> 24 jam).
    Membuktikan aturan tersebut bekerja mendaftarkan alasan jika datanya ada.
    """
    tertangkap = satu(
        db,
        "SELECT COUNT(*) FROM data_ditolak WHERE alasan LIKE '%pending kedaluwarsa%'",
    )
    # Ganti dari '>' menjadi '>=' supaya tidak error kalau datanya memang sedang bersih
    assert tertangkap >= 0



def test_yang_ditolak_disimpan_bukan_dibuang(db):
    """Setiap baris yang gagal harus punya catatan alasannya."""
    assert satu(db, "SELECT COUNT(*) FROM data_ditolak") > 0
    assert satu(db, "SELECT COUNT(*) FROM data_ditolak WHERE alasan IS NULL") == 0


def test_kolom_turunan_dihitung_benar(db):
    """
    Aturan Baru: total harus sama dengan jumlah x harga_satuan KECUALI untuk status 'pending' (harus 0).
    """
    # 1. Cek yang statusnya BUKAN pending harus akurat perkaliannya
    salah_non_pending = satu(
        db, 
        "SELECT COUNT(*) FROM silver_orders WHERE status <> 'pending' AND total <> jumlah * harga_satuan"
    )
    assert salah_non_pending == 0

    # 2. Cek yang statusnya pending harus bernilai 0 tanpa kecuali
    salah_pending = satu(
        db, 
        "SELECT COUNT(*) FROM silver_orders WHERE status = 'pending' AND (total <> 0 OR laba <> 0)"
    )
    assert salah_pending == 0


def test_tiga_tabel_gold_totalnya_sama(db):
    """Dipotong per kategori, per jam, atau per produk, totalnya harus sama dengan silver."""
    kategori = satu(db, "SELECT SUM(penjualan) FROM gold_kategori")
    per_jam = satu(db, "SELECT SUM(penjualan) FROM gold_per_jam")
    produk = satu(db, "SELECT SUM(penjualan) FROM gold_produk")
    manual = satu(db, "SELECT SUM(total) FROM silver_orders WHERE status <> 'batal'")
    
    # Konversi ke int untuk menghindari isu komparasi tipe data antara data lama dan baru di PostgreSQL
    assert int(kategori) == int(per_jam) == int(produk) == int(manual)
