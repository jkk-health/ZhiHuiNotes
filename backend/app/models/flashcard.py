from app.extensions import db


class Flashcard(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'),
                        nullable=False, index=True)
    note_id = db.Column(db.Integer, db.ForeignKey('note.id', ondelete='SET NULL'), index=True)
    note = db.relationship('Note')
    front = db.Column(db.String(500), nullable=False)
    back = db.Column(db.Text, nullable=False)
    # Fixed-width UTC timestamps sort chronologically in SQLite.
    due_at = db.Column(db.String(24), nullable=False, index=True)
    state = db.Column(db.Integer, nullable=False, default=0)
    stability = db.Column(db.Float, nullable=False, default=0)
    difficulty = db.Column(db.Float, nullable=False, default=0)
    elapsed_days = db.Column(db.Integer, nullable=False, default=0)
    scheduled_days = db.Column(db.Integer, nullable=False, default=0)
    learning_steps = db.Column(db.Integer, nullable=False, default=0)
    reps = db.Column(db.Integer, nullable=False, default=0)
    lapses = db.Column(db.Integer, nullable=False, default=0)
    last_review_at = db.Column(db.String(24))
    last_rating = db.Column(db.Integer)
    created_at = db.Column(db.String(24), nullable=False)
    updated_at = db.Column(db.String(24), nullable=False)

    def to_dict(self):
        return {column.name: getattr(self, column.name) for column in self.__table__.columns}
