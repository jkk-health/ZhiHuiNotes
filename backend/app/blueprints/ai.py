import logging

from flask import Blueprint, current_app, jsonify
from app.models import Note
from app.services import agent_bridge
from app.services.ai_service import generate
from app.services.api_utils import ApiError, identifier, owned, payload, text
from app.services.auth_service import login_required
from app.services.content_service import note_text

logger = logging.getLogger(__name__)

ai_bp = Blueprint('ai', __name__)


def run(user, kind):
    note = owned(Note, payload().get('note_id'), user.id)
    if note.is_deleted:
        raise ApiError('笔记在回收站中', 404)
    body = note_text(note)
    if not body.strip():
        raise ApiError('笔记正文为空，请先写下内容')
    config = {name: current_app.config[name] for name in
              ('DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL', 'DEEPSEEK_MODEL', 'AI_TIMEOUT_SECONDS')}
    return jsonify(generate(kind, body, config))


@ai_bp.post('/ai/summary')
@login_required
def summary(user):
    return run(user, 'summary')


@ai_bp.post('/ai/tags')
@login_required
def tags(user):
    return run(user, 'tags')


# ---------------------------------------------------------------- 知识 Agent --

@ai_bp.get('/ai/status')
@login_required
def agent_status(user):
    """索引与模型状态：前端据此提示「未建索引 / 未配置 Key」。"""
    return jsonify(agent_bridge.status(user.id))


@ai_bp.post('/ai/reindex')
@login_required
def agent_reindex(user):
    """重建当前用户的索引（增量复用未变更切片）。"""
    return jsonify(agent_bridge.reindex_user(user.id))


@ai_bp.post('/ai/ask')
@login_required
def agent_ask(user):
    """知识问答：body {question, mode: rag|agent, history: [...], note_id?}。"""
    data = payload()
    question = text(data.get('question'), '问题', 500)
    mode = data.get('mode', 'rag')
    if mode not in ('rag', 'agent'):
        raise ApiError('mode 只能是 rag 或 agent')

    history = data.get('history') or []
    if not isinstance(history, list) or len(history) > 20:
        raise ApiError('history 必须是最多 20 条的数组')

    note_id = None
    if data.get('note_id') is not None:
        note = owned(Note, data['note_id'], user.id)
        if note.is_deleted:
            raise ApiError('笔记在回收站中', 404)
        note_id = note.id

    conversation_id = None
    if data.get('conversation_id') is not None:
        conversation_id = identifier(data['conversation_id'])

    try:
        return jsonify(
            agent_bridge.ask(
                user.id,
                question,
                history=history,
                note_id=note_id,
                mode=mode,
                conversation_id=conversation_id,
            )
        )
    except ValueError as exc:
        raise ApiError(str(exc))
    except Exception:  # noqa: BLE001 - AI 故障不影响主站
        logger.exception("知识问答失败")
        raise ApiError('问答服务暂时不可用，请稍后重试（笔记数据不受影响）', 500)


# ---------------------------------------------------------------- 会话与记忆 --

@ai_bp.get('/ai/conversations')
@login_required
def agent_conversations(user):
    return jsonify(conversations=agent_bridge.list_conversations(user.id))


@ai_bp.get('/ai/conversations/<int:conversation_id>')
@login_required
def agent_conversation_detail(user, conversation_id):
    conversation = agent_bridge.conversation_detail(user.id, conversation_id)
    if conversation is None:
        raise ApiError('会话不存在', 404)
    return jsonify(conversation)


@ai_bp.delete('/ai/conversations/<int:conversation_id>')
@login_required
def agent_conversation_delete(user, conversation_id):
    if not agent_bridge.delete_conversation(user.id, conversation_id):
        raise ApiError('会话不存在', 404)
    return jsonify(message='会话已删除')


@ai_bp.get('/ai/memory')
@login_required
def agent_memories(user):
    return jsonify(memories=agent_bridge.memories(user.id))


@ai_bp.post('/ai/memory')
@login_required
def agent_memory_add(user):
    content = text(payload().get('content'), '记忆内容', 200)
    memory = agent_bridge.add_memory(user.id, content)
    if memory is None:
        raise ApiError('记忆内容不能为空')
    return jsonify(memory), 201


@ai_bp.delete('/ai/memory/<int:memory_id>')
@login_required
def agent_memory_delete(user, memory_id):
    if not agent_bridge.delete_memory(user.id, memory_id):
        raise ApiError('记忆不存在', 404)
    return jsonify(message='记忆已删除')
