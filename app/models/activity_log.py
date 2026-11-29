import uuid
from app.utils.extensions import db
from datetime import datetime
from sqlalchemy.dialects.postgresql import UUID, JSONB

class ActivityLog(db.Model):
    __tablename__ = 'activity_log'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    athlete_id = db.Column(UUID(as_uuid=True), db.ForeignKey('athlete.id'), nullable=False)
    
    source = db.Column(db.String(50), nullable=False) # e.g., 'strava', 'polar', 'terra'
    external_id = db.Column(db.String(255), nullable=True) # ID from the provider (e.g. Strava activity ID)
    
    name = db.Column(db.String(255), nullable=True)
    sport_type = db.Column(db.String(100), nullable=True)
    
    start_time = db.Column(db.DateTime, nullable=True)
    duration = db.Column(db.Integer, nullable=True) # in seconds or minutes (standardize to seconds)
    distance = db.Column(db.Float, nullable=True) # in meters
    calories = db.Column(db.Float, nullable=True)
    
    avg_hr = db.Column(db.Integer, nullable=True)
    max_hr = db.Column(db.Integer, nullable=True)
    
    # Raw payload for backup/debugging
    raw_payload = db.Column(JSONB, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationship
    athlete = db.relationship('Athlete', backref=db.backref('activities', lazy=True, cascade="all, delete-orphan"))

    def __repr__(self):
        return f"<ActivityLog {self.name} via {self.source}>"
