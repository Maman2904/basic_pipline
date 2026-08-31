import os
import psycopg2
from dotenv import load_dotenv

# 1. Muat variabel lingkungan dari file .env
load_dotenv()

def create_connection():
    """Fungsi untuk membuat koneksi ke PostgreSQL menggunakan konfigurasi dari .env"""
    try:
        # 2. Ambil nilai dari .env menggunakan os.getenv()
        connection = psycopg2.connect(
            database=os.getenv("DB_NAME"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            host=os.getenv("DB_HOST"),
            port=os.getenv("DB_PORT")
        )
        return connection
        
    except (Exception, psycopg2.Error) as error:
        print("Gagal terhubung ke database PostgreSQL:", error)
        return None

# Kode di bawah ini hanya berjalan jika file ini dieksekusi langsung
if __name__ == "__main__":
    print("Mencoba koneksi database...")
    conn = create_connection()
    if conn:
        print("Koneksi berhasil dan siap digunakan!")
        conn.close()
