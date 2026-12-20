from datetime import datetime
from app.extensions import db

class UserPreferences(db.Model):
    __tablename__='user_preferences'
    id=db.Column(db.Integer,primary_key=True)
    user_id=db.Column(db.Integer,db.ForeignKey('user.id',ondelete='CASCADE'),nullable=False,unique=True)
    state_json=db.Column(db.Text,nullable=False)
    updated_at=db.Column(db.DateTime,default=datetime.now,onupdate=datetime.now)
