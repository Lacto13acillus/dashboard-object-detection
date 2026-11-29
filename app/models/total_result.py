import uuid
from datetime import datetime
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from app.utils.extensions import db


class TotalResult(db.Model):
    """Model untuk tabel total_result di database Football_analysis."""
    __tablename__ = 'total_result'

    id = db.Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    total_passing = db.Column(db.Integer, nullable=False)
    passing_sukses = db.Column(db.Integer, nullable=False)
    passing_gagal = db.Column(db.Integer, nullable=False)
    akurasi_passing = db.Column(db.String(10))   # e.g. "85.50%"
    status = db.Column(db.String(20))             # "generated" atau "edited"
    parent_id = db.Column(db.String(36), nullable=True)  # FK ke id record generate awal
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    footprint = db.Column(
        db.String(60),
        db.ForeignKey('footprint_footprint.footprint', ondelete='SET NULL', onupdate='CASCADE'),
        nullable=True
    )

    def __repr__(self):
        return f'<TotalResult {self.id} status={self.status}>'

    @staticmethod
    def calculate_accuracy(total_passing, passing_sukses):
        """Hitung akurasi passing sebagai persentase string."""
        if total_passing and total_passing > 0:
            pct = round((passing_sukses / total_passing) * 100, 2)
            return f"{pct}%"
        return "0%"

    def to_dict(self):
        """Konversi model ke dictionary untuk JSON response."""
        return {
            'id': str(self.id),
            'total_passing': self.total_passing,
            'passing_sukses': self.passing_sukses,
            'passing_gagal': self.passing_gagal,
            'akurasi_passing': self.akurasi_passing,
            'status': self.status,
            'parent_id': str(self.parent_id) if self.parent_id else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'footprint': self.footprint,
        }
