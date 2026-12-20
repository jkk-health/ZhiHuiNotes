from flask import Blueprint, current_app, jsonify
from app.models import Note
from app.services.api_utils import ApiError, owned, payload
from app.services.auth_service import login_required
from app.services.content_service import note_text
from app.services.ai_service import generate
from app.services.flashcards import flashcard_id
from app.services.mindmap_service import generate as heading_map

ai_bp = Blueprint('ai', __name__)


def run(user, kind):
    note_id = payload().get('note_id')
    note = owned(Note, flashcard_id(note_id) if kind == 'flashcards' else note_id, user.id)
    if note.is_deleted:
        raise ApiError('笔记在回收站中', 404)
    body = note_text(note, mark_headings=kind == 'flashcards')
    if not body.strip():
        raise ApiError('笔记正文为空，请先写下内容')
    if kind == 'mindmap':
        body = f'笔记标题: {note.title}\n\n{body}'
    elif kind == 'flashcards':
        body = '# ' + ' '.join(note.title.split()) + '\n\n' + body
    config = {name: current_app.config[name] for name in
              ('DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL', 'DEEPSEEK_MODEL', 'AI_TIMEOUT_SECONDS')}
    result = generate(kind, body, config)
    if kind == 'mindmap':
        if result['engine'] == 'local':
            structured = heading_map(note)
            if structured['data']['children']:
                result['map_json'] = structured
        # Documents without headings keep the text-based fallback.
        result['map_json']['data']['topic'] = note.title[:200]
        result['map_json']['meta']['name'] = note.title[:200]
    return jsonify(result)


@ai_bp.post('/ai/summary')
@login_required
def summary(user):
    return run(user, 'summary')


@ai_bp.post('/ai/tags')
@login_required
def tags(user):
    return run(user, 'tags')


@ai_bp.post('/ai/mindmap')
@login_required
def mindmap(user):
    return run(user, 'mindmap')


@ai_bp.post('/ai/flashcards')
@login_required
def flashcards(user):
    return run(user, 'flashcards')
