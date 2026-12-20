from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from flask import Blueprint, jsonify, request
from sqlalchemy import func, or_

from app.extensions import db
from app.models import Bill, Flashcard, Mindmap, Note, Todo
from app.services.auth_service import login_required
from app.services.flashcards import timestamp


dashboard_bp = Blueprint('dashboard', __name__)
CHINA = timezone(timedelta(hours=8))


def active_notes(user_id):
    return Note.query.filter_by(user_id=user_id, is_deleted=False)


@dashboard_bp.get('/search')
@login_required
def search(user):
    term = request.args.get('q', '').strip()
    groups = {
        'notes': (active_notes(user.id), Note.id, Note.title, (Note.title, Note.content_md)),
        'todos': (Todo.query.filter_by(user_id=user.id), Todo.id, Todo.title, (Todo.title,)),
        'mindmaps': (Mindmap.query.filter_by(user_id=user.id), Mindmap.id, Mindmap.title, (Mindmap.title,)),
        'flashcards': (Flashcard.query.filter_by(user_id=user.id), Flashcard.id, Flashcard.front,
                       (Flashcard.front, Flashcard.back)),
    }
    return jsonify({
        group: [{'id': row_id, 'title': title} for row_id, title in query.with_entities(key, label)
                .filter(or_(*(column.icontains(term, autoescape=True) for column in fields)))
                .order_by(key.desc()).limit(6)] if term else []
        for group, (query, key, label, fields) in groups.items()
    })


def utc_string(instant):
    return instant.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


@dashboard_bp.get('/dashboard')
@login_required
def dashboard(user):
    now = datetime.fromisoformat(timestamp())
    today = now.astimezone(CHINA).date()
    first = today - timedelta(days=89)
    window_start = datetime.combine(first, time.min, tzinfo=CHINA)
    # Older note and todo timestamps are written in the server's local time.
    local_start = window_start.astimezone().replace(tzinfo=None)
    activity = {(first + timedelta(days=i)).isoformat(): 0 for i in range(90)}

    notes = active_notes(user.id)
    todos = Todo.query.filter_by(user_id=user.id)
    open_todos = todos.filter_by(done=False)
    flashcards = Flashcard.query.filter_by(user_id=user.id)
    note_count, characters = notes.with_entities(
        func.count(Note.id), func.coalesce(func.sum(func.length(Note.content_md)), 0)).one()
    recent = notes.with_entities(Note.id, Note.title, Note.updated_at).order_by(
        Note.updated_at.desc(), Note.id.desc()).limit(5)
    for events in (
            (when for when, in notes.with_entities(Note.updated_at).filter(Note.updated_at >= local_start)),
            (when for when, in todos.with_entities(Todo.created_at).filter(Todo.created_at >= local_start)),
            (datetime.fromisoformat(when) for when, in flashcards.with_entities(Flashcard.last_review_at)
             .filter(Flashcard.last_review_at >= utc_string(window_start)))):
        for instant in events:
            day = instant.astimezone(CHINA).date().isoformat()
            if day in activity:
                activity[day] += 1

    month_start = today.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    sums = dict(db.session.query(Bill.type, func.sum(Bill.amount)).filter(
        Bill.user_id == user.id, Bill.bill_date >= month_start, Bill.bill_date < next_month)
        .group_by(Bill.type).all())
    income = sums.get(Bill.TYPE_INCOME, Decimal(0))
    expense = sums.get(Bill.TYPE_EXPENSE, Decimal(0))
    return jsonify(
        counts={'notes': note_count, 'characters': characters, 'open_todos': open_todos.count(),
                'overdue_todos': open_todos.filter(Todo.due_date < today).count(),
                'due_flashcards': flashcards.filter(Flashcard.due_at <= utc_string(now)).count(),
                'mindmaps': Mindmap.query.filter_by(user_id=user.id).count()},
        heatmap=[{'date': day, 'count': count} for day, count in activity.items()],
        recent_notes=[{'id': key, 'title': title, 'updated_at': utc_string(updated_at)}
                      for key, title, updated_at in recent],
        month_bill={'month': month_start.isoformat()[:7], 'income': float(income),
                    'expense': float(expense), 'balance': float(income - expense)},
    )
