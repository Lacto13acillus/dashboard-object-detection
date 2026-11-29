import uuid
from app.utils.extensions import db
from datetime import datetime
from sqlalchemy.dialects.postgresql import UUID, JSONB

class DailyMetrics(db.Model):
    __tablename__ = 'daily_metrics'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    athlete_id = db.Column(UUID(as_uuid=True), db.ForeignKey('athlete.id'), nullable=False)
    
    date = db.Column(db.Date, nullable=False)
    source = db.Column(db.String(50), nullable=False) # e.g., 'strava', 'whoop', 'polar', 'huawei', 'terra'
    
    # Core Metrics
    recovery_score = db.Column(db.Integer, nullable=True) # 0-100
    strain_score = db.Column(db.Float, nullable=True) # E.g., WHOOP 0-21, or Polar Cardio Load
    hrv = db.Column(db.Float, nullable=True) # ms
    resting_hr = db.Column(db.Integer, nullable=True) # bpm
    
    # Sleep Data
    sleep_score = db.Column(db.Integer, nullable=True) # 0-100
    sleep_duration = db.Column(db.Integer, nullable=True) # minutes
    
    # Raw payload for backup/debugging
    raw_payload = db.Column(JSONB, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationship
    athlete = db.relationship('Athlete', backref=db.backref('daily_metrics', lazy=True, cascade="all, delete-orphan"))

    def __repr__(self):
        return f"<DailyMetrics {self.date} from {self.source}>"
