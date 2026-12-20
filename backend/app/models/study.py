"""每位用户的一份学习工作区；JSON 格式同时用于安卓离线个人版。"""
from datetime import datetime

from app.extensions import db


class StudyWorkspace(db.Model):
    __tablename__ = "study_workspace"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    state_json = db.Column(db.Text, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
