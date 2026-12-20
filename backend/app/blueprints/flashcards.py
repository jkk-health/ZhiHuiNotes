from flask import Blueprint, jsonify, request
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Flashcard, Note
from app.services.api_utils import ApiError, linked_note, owned, payload, query_id, source_note, text
from app.services.auth_service import login_required
from app.services.flashcards import (BACK_LIMIT, BATCH_LIMIT, FRONT_LIMIT, card_text,
                                     flashcard_id, review_fields, timestamp)


flashcards_bp = Blueprint('flashcards', __name__)


def serialize(card):
    return {**card.to_dict(), 'source_note': source_note(card)}


def source_id(value, user_id, existing=None):
    return linked_note(flashcard_id(value), user_id, existing) if value is not None else None


@flashcards_bp.get('/flashcards')
@login_required
def listing(user):
    query = Flashcard.query.filter_by(user_id=user.id).options(joinedload(Flashcard.note).load_only(
        Note.id, Note.user_id, Note.title, Note.is_deleted))
    if 'note_id' in request.args:
        query = query.filter_by(note_id=flashcard_id(query_id(request.args['note_id'])))
    if 'due_only' in request.args:
        due_only = request.args['due_only']
        if due_only not in {'0', '1'}:
            raise ApiError('到期筛选必须为 0 或 1')
        if due_only == '1':
            query = query.filter(Flashcard.due_at <= timestamp())
    return jsonify([serialize(card) for card in query.order_by(Flashcard.due_at, Flashcard.id)])


@flashcards_bp.post('/flashcards')
@login_required
def create(user):
    data = payload()
    batch = 'items' in data
    items = data['items'] if batch else [data]
    if not isinstance(items, list) or not 1 <= len(items) <= BATCH_LIMIT:
        raise ApiError(f'每次保存 1 至 {BATCH_LIMIT} 张闪卡')
    note_id = source_id(data.get('note_id'), user.id)
    now = timestamp()
    cards = [Flashcard(user_id=user.id, note_id=note_id, due_at=now,
                       created_at=now, updated_at=now, **card_text(item)) for item in items]
    db.session.add_all(cards)
    db.session.commit()
    result = [serialize(card) for card in cards]
    return jsonify(result if batch else result[0]), 201


@flashcards_bp.put('/flashcards/<int:item_id>')
@login_required
def update(user, item_id):
    card = owned(Flashcard, flashcard_id(item_id), user.id)
    data = payload()
    if 'front' in data:
        card.front = text(data['front'], '问题', FRONT_LIMIT)
    if 'back' in data:
        card.back = text(data['back'], '答案', BACK_LIMIT)
    if 'note_id' in data:
        card.note_id = source_id(data['note_id'], user.id, card.note_id)
    card.updated_at = timestamp()
    db.session.commit()
    return jsonify(serialize(card))


@flashcards_bp.delete('/flashcards/<int:item_id>')
@login_required
def delete(user, item_id):
    db.session.delete(owned(Flashcard, flashcard_id(item_id), user.id))
    db.session.commit()
    return jsonify(message='闪卡已删除')


@flashcards_bp.post('/flashcards/<int:item_id>/review')
@login_required
def review(user, item_id):
    card = owned(Flashcard, flashcard_id(item_id), user.id)
    fields = review_fields(card, payload(), timestamp())
    count = Flashcard.query.filter_by(id=card.id, user_id=user.id, reps=card.reps).update(
        fields, synchronize_session=False)
    if count != 1:
        raise ApiError('复习进度已更新，请刷新后再试', 409)
    db.session.commit()
    return jsonify(serialize(card))
