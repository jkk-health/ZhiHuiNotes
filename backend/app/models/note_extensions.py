from datetime import datetime

from app.extensions import db


class NoteRevision(db.Model):
    __tablename__ = 'note_revision'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False, index=True)
    note_id = db.Column(db.Integer, db.ForeignKey('note.id', ondelete='CASCADE'), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    content_html = db.Column(db.Text, nullable=False)
    content_md = db.Column(db.Text, nullable=False)
    tags_json = db.Column(db.JSON, nullable=False)
    char_count = db.Column(db.Integer, nullable=False)
    byte_count = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    def serialize(self):
        return {'id': self.id, 'note_id': self.note_id, 'title': self.title,
                'char_count': self.char_count, 'created_at': self.created_at.isoformat(),
                'content_html': self.content_html, 'content_md': self.content_md, 'tags': self.tags_json}


class NoteTemplate(db.Model):
    __tablename__ = 'note_template'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    content_html = db.Column(db.Text, nullable=False)
    content_md = db.Column(db.Text, nullable=False)
    tags = db.Column('tags_json', db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    def serialize(self):
        return {'id': self.id, 'name': self.name, 'category': self.category,
                'content_html': self.content_html, 'content_md': self.content_md, 'tags': self.tags,
                'created_at': self.created_at.isoformat()}
