import uuid
from datetime import datetime
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from app.utils.extensions import db


class PlayerResult(db.Model):
    """Model untuk tabel player_result di database Football_analysis."""
    __tablename__ = 'player_result'

    id = db.Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    total_result_id = db.Column(
        PG_UUID(as_uuid=True),
        db.ForeignKey('total_result.id', ondelete='SET NULL', onupdate='CASCADE'),
        nullable=True
    )
    player = db.Column(db.String(100), nullable=True)
    total_passing = db.Column(db.Integer, nullable=True)
    passing_sukses = db.Column(db.Integer, nullable=True)
    passing_gagal = db.Column(db.Integer, nullable=True)
    akurasi_passing = db.Column(db.String(50))
    status = db.Column(db.String(50))  # "generated" atau "edited"
    parent_id = db.Column(db.String(50), nullable=True)  # FK ke id record generated awal
    footprint = db.Column(
        db.String(60),
        db.ForeignKey('footprint_footprint.footprint', ondelete='SET NULL', onupdate='CASCADE'),
        nullable=True
    )

    # Relationship ke TotalResult
    total_result = db.relationship('TotalResult', backref=db.backref('player_results', lazy=True))

    def __repr__(self):
        return f'<PlayerResult {self.id} player={self.player} status={self.status}>'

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
            'total_result_id': str(self.total_result_id) if self.total_result_id else None,
            'player': self.player,
            'total_passing': self.total_passing,
            'passing_sukses': self.passing_sukses,
            'passing_gagal': self.passing_gagal,
            'akurasi_passing': self.akurasi_passing,
            'status': self.status,
            'parent_id': str(self.parent_id) if self.parent_id else None,
            'footprint': self.footprint,
        }
