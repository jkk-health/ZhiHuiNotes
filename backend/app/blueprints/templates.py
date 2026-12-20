from flask import Blueprint, jsonify

from app.extensions import db
from app.models import NoteTemplate
from app.services.api_utils import ApiError, owned, payload, text
from app.services.auth_service import login_required
from app.services.content_service import clean_html, parse_html


templates_bp = Blueprint('templates', __name__)


def apply(template, data):
    template.name = text(data.get('name'), '模板名称', 100)
    template.category = text(data.get('category', ''), '分类', 50, required=False)
    html = data.get('content_html')
    if not isinstance(html, str) or len(html.encode('utf-8')) > 8 * 1024 * 1024:
        raise ApiError('模板正文须为 HTML 字符串且不超过 8MB')
    try:
        template.content_html = clean_html(html)
    except ValueError as error:
        raise ApiError(str(error)) from error
    template.content_md = parse_html(template.content_html).text
    tags = data.get('tags', [])
    if not isinstance(tags, list) or len(tags) > 30:
        raise ApiError('标签必须是数组，最多30个')
    template.tags = list(dict.fromkeys(text(tag, '标签', 50) for tag in tags))


@templates_bp.get('/templates')
@login_required
def list_templates(user):
    rows = NoteTemplate.query.filter_by(user_id=user.id).order_by(NoteTemplate.id.desc())
    return jsonify([item.serialize() for item in rows])


@templates_bp.post('/templates')
@login_required
def create(user):
    template = NoteTemplate(user_id=user.id)
    apply(template, payload())
    db.session.add(template)
    db.session.commit()
    return jsonify(template.serialize()), 201


@templates_bp.put('/templates/<int:item_id>')
@login_required
def update(user, item_id):
    template = owned(NoteTemplate, item_id, user.id)
    apply(template, payload())
    db.session.commit()
    return jsonify(template.serialize())


@templates_bp.delete('/templates/<int:item_id>')
@login_required
def delete(user, item_id):
    db.session.delete(owned(NoteTemplate, item_id, user.id))
    db.session.commit()
    return jsonify(message='已删除')
