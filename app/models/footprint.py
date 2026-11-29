# app/models/footprint.py
# Model untuk tabel footprint_footprint di database Football_analysis.
from datetime import datetime, timezone
from app.utils.extensions import db


class Footprint(db.Model):
    """Model untuk tabel footprint_footprint — mirror dari Champion API footprint data.
    
    Note: kolom 'hasJerseyNumber' sengaja tidak di-map di sini.
    Kolom tersebut tetap ada di DB (nullable), tapi SQLAlchemy tidak menyentuhnya
    sehingga akan selalu NULL. Ini menghindari masalah quoting case-sensitive di PostgreSQL.
    """
    __tablename__ = 'footprint_footprint'

    footprint = db.Column(db.String(60), primary_key=True)
    media = db.Column(db.String(500), nullable=True)
    training_id = db.Column(db.String(60), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))
    category_id = db.Column(db.String(50), nullable=True)
    # hasJerseyNumber — intentionally skipped, always NULL
    media_after = db.Column(db.String(500), nullable=True)
    type = db.Column(db.String(60), nullable=True)  # "manual" atau "auto" — dipindahkan dari total_result

    # Relationships — FK sekarang ada di total_result dan player_result
    total_results = db.relationship('TotalResult', backref=db.backref('footprint_record', lazy=True), lazy=True)
    player_results = db.relationship('PlayerResult', backref=db.backref('footprint_record', lazy=True), lazy=True)

    def __repr__(self):
        return f'<Footprint {self.footprint} category={self.category_id}>'

    def to_dict(self):
        media_after_val = self.media_after
        if media_after_val:
            # Jika sudah berupa URL (S3), langsung gunakan apa adanya
            if media_after_val.startswith(('http://', 'https://')):
                pass  # Sudah URL, tidak perlu normalize
            else:
                # Local path — normalize ke relative static/ path
                media_after_val = media_after_val.replace('\\', '/')
                if 'static/' in media_after_val:
                    media_after_val = media_after_val[media_after_val.find('static/'):]
        return {
            'footprint': self.footprint,
            'media': self.media,
            'training_id': self.training_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'category_id': self.category_id,
            'media_after': media_after_val,
            'type': self.type,
        }
