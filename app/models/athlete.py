import uuid
from app.utils.extensions import db
from datetime import datetime
from sqlalchemy.dialects.postgresql import UUID

class Athlete(db.Model):
    __tablename__ = 'athlete'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=True)
    
    # OAuth Tokens
    strava_access_token = db.Column(db.String(1024), nullable=True)
    strava_refresh_token = db.Column(db.String(1024), nullable=True)
    strava_expires_at = db.Column(db.Integer, nullable=True) # Unix timestamp
    
    whoop_access_token = db.Column(db.String(1024), nullable=True)
    whoop_refresh_token = db.Column(db.String(1024), nullable=True)
    
    polar_access_token = db.Column(db.String(1024), nullable=True)
    
    huawei_access_token = db.Column(db.String(1024), nullable=True)
    huawei_refresh_token = db.Column(db.String(1024), nullable=True)
    
    # Provider User IDs
    strava_athlete_id = db.Column(db.String(100), unique=True, nullable=True)
    terra_user_id = db.Column(db.String(255), unique=True, nullable=True)
    whoop_user_id = db.Column(db.String(255), unique=True, nullable=True)
    polar_user_id = db.Column(db.String(255), unique=True, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Athlete {self.name}>"
