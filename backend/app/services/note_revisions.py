import json
from sqlalchemy import text

from app.extensions import db
from app.models import NoteRevision


MIB = 1024 * 1024
HISTORY_BYTES = 16 * MIB


def start_write():
    if db.engine.dialect.name == 'sqlite':
        db.session.execute(text('BEGIN IMMEDIATE'))


def snapshot(note):
    return {'title': note.title, 'content_html': note.content_html, 'content_md': note.content_md,
            'tags_json': sorted(tag.name for tag in note.tags)}


def rows(note):
    return NoteRevision.query.filter_by(user_id=note.user_id, note_id=note.id)


def remember(note, previous):
    if previous == snapshot(note):
        return
    size = len(json.dumps(previous, ensure_ascii=False).encode('utf-8'))
    db.session.add(NoteRevision(user_id=note.user_id, note_id=note.id, **previous,
                                char_count=len(previous['content_md']), byte_count=size))
    db.session.flush()
    limit = 5 if max(len(html.encode('utf-8')) for html in
                     (previous['content_html'], note.content_html)) > MIB else 20
    expired = [revision_id for (revision_id,) in rows(note).with_entities(
        NoteRevision.id).order_by(NoteRevision.id.desc()).offset(limit)]
    if expired:
        rows(note).filter(NoteRevision.id.in_(expired)).delete(synchronize_session=False)
    history = NoteRevision.query.filter_by(user_id=note.user_id).with_entities(
        NoteRevision.id, NoteRevision.byte_count).order_by(NoteRevision.id.desc())
    total = 0
    expired = []
    for revision_id, byte_count in history:
        total += byte_count
        if total > HISTORY_BYTES:
            expired.append(revision_id)
    if expired:
        NoteRevision.query.filter_by(user_id=note.user_id).filter(
            NoteRevision.id.in_(expired)).delete(synchronize_session=False)
