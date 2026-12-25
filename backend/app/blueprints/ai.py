from flask import Blueprint, current_app, jsonify
from app.models import Note
from app.services.api_utils import ApiError, owned, payload
from app.services.auth_service import login_required
from app.services.content_service import note_text
from app.services.ai_service import generate
from app.services.flashcards import flashcard_id
from app.services.mindmap_service import generate as heading_map

ai_bp = Blueprint('ai', __name__)
# AI蓝图：摘要、标签、导图、闪卡四个接口共用run()。
# 远程调用受8秒等待预算与4个并发槽限制；缺Key、鉴权失败、超时或返回非法时，
# 由ai_service.generate()自动降级到本地规则引擎，并在结果里标明engine与reason。


def run(user, kind):
    # 校验笔记归属与正文非空；导图/闪卡会额外带上标题供模型或本地规则使用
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
    # 只传AI需要的四项配置，避免把其他应用配置带进服务层
    config = {name: current_app.config[name] for name in
              ('DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL', 'DEEPSEEK_MODEL', 'AI_TIMEOUT_SECONDS')}
    result = generate(kind, body, config)
    if kind == 'mindmap':
        # 本地降级时优先按标题层级生成导图；无标题文档保留原文本规则兜底
        if result['engine'] == 'local':
            structured = heading_map(note)
            if structured['data']['children']:
                result['map_json'] = structured
        # Documents without headings keep the text-based fallback.
        result['map_json']['data']['topic'] = note.title[:200]
        result['map_json']['meta']['name'] = note.title[:200]
    return jsonify(result)


# 以下四个接口均需登录，请求体传note_id，返回结果只做候选展示不直接落库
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
