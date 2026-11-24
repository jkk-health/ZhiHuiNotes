"""Flask 与独立 Agent 包之间的桥。

职责只有三件：把 ORM 笔记转成纯文本记录、调用 Agent、把异常挡在
HTTP 层之外。Agent 不直接碰主数据库，越权过滤在这里完成。
"""
import logging

from flask import current_app

from app.models import Note, Todo
from app.services import content_service
from agent import Agent, AgentConfig

logger = logging.getLogger(__name__)


def _config_mapping() -> dict:
    config = current_app.config
    return {
        "index_path": config["AGENT_INDEX_PATH"],
        "embedding_api_key": config["EMBEDDING_API_KEY"],
        "embedding_base_url": config["EMBEDDING_BASE_URL"],
        "embedding_model": config["EMBEDDING_MODEL"],
        "embedding_timeout": config["EMBEDDING_TIMEOUT_SECONDS"],
        "embedding_batch_size": config["EMBEDDING_BATCH_SIZE"],
        "chat_api_key": config["DEEPSEEK_API_KEY"],
        "chat_base_url": config["DEEPSEEK_BASE_URL"],
        "chat_model": config["DEEPSEEK_MODEL"],
        "chat_timeout": config["AI_CHAT_TIMEOUT_SECONDS"],
        "chunk_size": config["AGENT_CHUNK_SIZE"],
        "chunk_overlap": config["AGENT_CHUNK_OVERLAP"],
        "top_k": config["AGENT_TOP_K"],
        "max_rounds": config["AGENT_MAX_ROUNDS"],
    }


def get_agent() -> Agent:
    """按应用实例缓存 Agent（索引路径在测试中会被覆盖）。"""
    agent = current_app.extensions.get("zhihui_agent")
    if agent is None:
        agent = Agent(AgentConfig.from_mapping(_config_mapping()))
        current_app.extensions["zhihui_agent"] = agent
    return agent


def note_record(note: Note) -> dict:
    """把笔记转成 Agent 需要的纯文本记录（沿用后端的 nh3 清洗链路）。"""
    html = content_service.note_html(note)
    parsed = content_service.parse_html(html)
    return {
        "id": note.id,
        "title": note.title,
        "text": parsed.text,
        "headings": [text for _, text in parsed.headings],
        "created_at": note.created_at.isoformat() if note.created_at else None,
        "updated_at": note.updated_at.isoformat() if note.updated_at else None,
    }


def index_note_safe(note: Note) -> None:
    """笔记写接口调用：索引失败只记日志，不影响主流程。"""
    if not current_app.config.get("AGENT_AUTO_INDEX", True):
        return
    try:
        get_agent().index_note(note.user_id, note_record(note))
    except Exception as exc:  # noqa: BLE001
        logger.warning("笔记 %s 索引失败：%s", getattr(note, "id", "?"), exc)


def remove_note_safe(note_id: int) -> None:
    try:
        get_agent().remove_note(note_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("笔记 %s 清理索引失败：%s", note_id, exc)


def reindex_user(user_id: int) -> dict:
    notes = Note.query.filter_by(user_id=user_id, is_deleted=False).all()
    result = get_agent().sync_user(user_id, [note_record(note) for note in notes])
    result.update({"vectorized": get_agent().embedder.enabled})
    return result


def status(user_id: int) -> dict:
    return get_agent().status(user_id)


def ask(
    user_id: int,
    question: str,
    *,
    history=None,
    note_id=None,
    mode="rag",
    conversation_id=None,
) -> dict:
    agent = get_agent()
    # 首次使用 / 种子数据导入后：不用用户先点“重建索引”
    if agent.status(user_id)["chunks"] == 0:
        reindex_user(user_id)

    return agent.ask(
        user_id,
        question,
        history=history,
        note_id=note_id,
        mode=mode,
        conversation_id=conversation_id,
        note_loader=_make_note_loader(user_id),
        todo_provider=_make_todo_provider(user_id),
    )


def list_conversations(user_id: int) -> list[dict]:
    return get_agent().list_conversations(user_id)


def conversation_detail(user_id: int, conversation_id: int) -> dict | None:
    return get_agent().conversation_detail(user_id, conversation_id)


def delete_conversation(user_id: int, conversation_id: int) -> bool:
    return get_agent().delete_conversation(user_id, conversation_id)


def memories(user_id: int) -> list[dict]:
    return get_agent().memories(user_id)


def add_memory(user_id: int, content: str) -> dict | None:
    return get_agent().add_memory(user_id, content)


def delete_memory(user_id: int, memory_id: int) -> bool:
    return get_agent().delete_memory(user_id, memory_id)


def _make_note_loader(user_id: int):
    """按当前请求用户生成只读加载器（Agent 本身不持有用户身份）。"""

    def load(note_id: int):
        note = Note.query.filter_by(id=note_id, user_id=user_id, is_deleted=False).first()
        if note is None:
            return None
        return {"id": note.id, "title": note.title, "text": note_record(note)["text"]}

    return load


def _make_todo_provider(user_id: int):
    """按当前用户生成待办快照（含关联笔记标题），只读。"""

    def load():
        todos = (
            Todo.query.filter_by(user_id=user_id)
            .order_by(Todo.done, Todo.due_date.is_(None), Todo.due_date, Todo.id.desc())
            .all()
        )
        note_ids = {todo.note_id for todo in todos if todo.note_id}
        titles = {}
        if note_ids:
            titles = {
                note.id: note.title
                for note in Note.query.filter(Note.id.in_(note_ids), Note.user_id == user_id).all()
            }
        return [
            {
                "id": todo.id,
                "title": todo.title,
                "done": bool(todo.done),
                "due_date": todo.due_date.isoformat() if todo.due_date else None,
                "note_id": todo.note_id,
                "note_title": titles.get(todo.note_id, ""),
            }
            for todo in todos
        ]

    return load
