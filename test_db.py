from app import create_app
from app.utils.extensions import db
from sqlalchemy import text

def test_connection():
    app = create_app()
    with app.app_context():
        try:
            # Mencoba mengeksekusi query sederhana
            db.session.execute(text('SELECT 1'))
            print("✅ BERHASIL: Koneksi ke PostgreSQL ('Football_analysis') sukses!")
        except Exception as e:
            print("❌ GAGAL: Tidak dapat terhubung ke database.")
            print(f"Error detail: {e}")

if __name__ == '__main__':
    test_connection()
