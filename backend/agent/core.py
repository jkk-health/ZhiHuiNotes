"""Agent 内核：索引、检索、多轮问答、工具调用。

调用方（Flask 或独立进程）负责提供笔记内容与用户身份；本模块不访问
主数据库，也不 import Flask。
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
import hashlib
import json
import logging
import re

from agent.chunking import chunk_text
from agent.clients import ChatClient, EmbeddingClient
from agent.memory import MemoryStore
from agent.retrieval import encode_vector, rank
from agent.store import ChunkStore

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "你是「智汇笔记」的个人知识助手。只能依据提供的【笔记片段】和【待办清单】回答，"
    "不得使用之外的知识，也不得编造。若两者都不足，明确说明"
    "「你的笔记和待办里没有相关内容」，可以补充检索到的相近主题。\n"
    "要求：中文回答；先结论后分点；每处论断后用 [编号] 标注来源；"
    "引用原文保持简短，不要整段照抄。"
)

AGENT_PROMPT = (
    "你是「智汇笔记」的个人知识助手，可以调用工具检索用户的笔记和待办。\n"
    "工作方式：\n"
    "1. 笔记问题先调用 search_notes；结果不足时换关键词再搜，或调用 get_note 读全文；\n"
    "2. 待办、截止日期、逾期、完成情况等问题调用 list_todos；\n"
    "3. 最多检索 3 次，不要重复同一句话；\n"
    "4. 只能依据工具返回的内容回答，不得编造；没有就明确说明；\n"
    "5. 用中文回答，先结论后分点，并用工具结果里的 ref 编号标注来源，如 [1][2]。"
)

CHAT_PROMPT = (
    "你是「智汇笔记」的 AI 助手。你既能正常聊天，也能帮用户查笔记和待办。\n"
    "1. 普通问题（问候、算术、常识、写作、解释概念）直接、准确、简洁地回答；\n"
    "2. 算术/计算类问题给出结果，并用一两句话说明计算过程；\n"
    "3. 涉及用户的个人事实（他的笔记、待办、偏好、经历）时，只能依据【长期记忆】"
    "和提供的资料，没有就明确说没有记录，不要编造；\n"
    "4. 不要声称能访问实时信息、天气或外部系统；不确定就说明不确定；\n"
    "5. 用中文回答，语气自然，不要每次都用固定模板。"
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_notes",
            "description": "在用户全部笔记中做语义 + 关键词混合检索，返回最相关的片段。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词或自然语言问题"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 8},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_note",
            "description": "按 id 读取一篇笔记的完整正文。",
            "parameters": {
                "type": "object",
                "properties": {"note_id": {"type": "integer"}},
                "required": ["note_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_todos",
            "description": "列出用户的待办，可按完成状态、截止时间和关键词筛选。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "标题关键词，可选"},
                    "status": {
                        "type": "string",
                        "enum": ["pending", "done", "all"],
                        "description": "pending=未完成，done=已完成，all=全部",
                    },
                    "due": {
                        "type": "string",
                        "enum": ["today", "week", "overdue", "all"],
                        "description": "today=今天到期，week=未来7天，overdue=已逾期",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_recent_notes",
            "description": "按更新时间列出最近写过的笔记，用于“今天/昨天/本周学了什么”这类时间范围问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 30,
                        "description": "0=今天，1=昨天，7=最近一周，30=最近一月",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                },
            },
        },
    },
]


@dataclass
class AgentConfig:
    index_path: str
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_model: str = ""
    embedding_timeout: int = 20
    embedding_batch_size: int = 16
    chat_api_key: str = ""
    chat_base_url: str = ""
    chat_model: str = ""
    chat_timeout: int = 30
    chunk_size: int = 420
    chunk_overlap: int = 80
    top_k: int = 6
    max_rounds: int = 4
    extras: dict = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, data: dict) -> "AgentConfig":
        fields = {name: data[name] for name in cls.__dataclass_fields__ if name in data and name != "extras"}
        return cls(**fields)


class Agent:
    def __init__(self, config: AgentConfig, note_loader=None):
        self.config = config
        self.store = ChunkStore(config.index_path)
        self.memory = MemoryStore(config.index_path)
        self.embedder = EmbeddingClient(
            config.embedding_api_key,
            config.embedding_base_url,
            config.embedding_model,
            timeout=config.embedding_timeout,
            batch_size=config.embedding_batch_size,
        )
        self.chat = ChatClient(
            config.chat_api_key,
            config.chat_base_url,
            config.chat_model,
            timeout=config.chat_timeout,
        )
        self.note_loader = note_loader

    # ------------------------------------------------------------ 索引 --

    def sync_user(self, user_id: int, notes: list[dict]) -> dict:
        """全量同步某用户的笔记（用于首次建库/重建索引）。"""
        keep = set()
        chunks = embedded = 0
        for record in notes:
            note_id = int(record["id"])
            keep.add(note_id)
            result = self._index_record(user_id, record)
            chunks += result["chunks"]
            embedded += result["embedded"]
        self.store.delete_missing(user_id, keep)
        return {"notes": len(keep), "chunks": chunks, "embedded": embedded}

    def index_note(self, user_id: int, record: dict) -> dict:
        """单篇增量索引（笔记新增/修改后调用）。"""
        return self._index_record(user_id, record)

    def _index_record(self, user_id: int, record: dict) -> dict:
        note_id = int(record["id"])
        title = (record.get("title") or "")[:200]
        text = record.get("text") or ""
        headings = record.get("headings") or []
        chunks = chunk_text(
            title,
            text,
            size=self.config.chunk_size,
            overlap=self.config.chunk_overlap,
            headings=headings,
        )

        existing = self.store.existing(note_id)
        entries: list[dict] = []
        pending: list[tuple[int, str]] = []
        model = self.embedder.model if self.embedder.enabled else ""

        for index, chunk in enumerate(chunks):
            fingerprint = hashlib.sha1(
                f"{title}\n{chunk.get('heading') or ''}\n{chunk.get('text') or ''}".encode("utf-8")
            ).hexdigest()
            old = existing.get(index)
            reusable = (
                old is not None
                and old.get("content_hash") == fingerprint
                and old.get("embedding") is not None
                and old.get("embedding_model") == model
            )
            entry = {
                "text": chunk.get("text") or "",
                "heading": chunk.get("heading") or "",
                "hash": fingerprint,
                "embedding": old.get("embedding") if reusable else None,
                "dim": old.get("embedding_dim") if reusable else None,
                "model": old.get("embedding_model") if reusable else None,
            }
            if self.embedder.enabled and not reusable:
                pending.append((index, _embed_input(title, chunk)))
            entries.append(entry)

        embedded = 0
        if pending:
            vectors = self.embedder.embed([text for _, text in pending])
            if vectors:
                for (index, _), vector in zip(pending, vectors):
                    entries[index]["embedding"] = encode_vector(vector)
                    entries[index]["dim"] = len(vector)
                    entries[index]["model"] = model
                    embedded += 1

        self.store.replace_note(
            user_id,
            note_id,
            title,
            entries,
            created_at=record.get("created_at") or "",
            updated_at=record.get("updated_at") or "",
        )
        return {"chunks": len(entries), "embedded": embedded}

    def remove_note(self, note_id: int) -> None:
        self.store.delete_note(note_id)

    def status(self, user_id: int) -> dict:
        counts = self.store.counts(user_id)
        return {
            **counts,
            "embedding_enabled": self.embedder.enabled,
            "embedding_model": self.embedder.model if self.embedder.enabled else "",
            "embedding_error": self.embedder.last_error if self.embedder.enabled else "",
            "llm_enabled": self.chat.enabled,
            "llm_model": self.chat.model if self.chat.enabled else "",
            "llm_error": self.chat.last_error if self.chat.enabled else "",
        }

    # ------------------------------------------------------------ 检索 --

    def search(
        self,
        user_id: int,
        query: str,
        *,
        top_k: int | None = None,
        note_id: int | None = None,
    ) -> list[dict]:
        rows = self.store.rows(user_id, note_id=note_id)
        if not rows:
            return []
        query_vector = self.embedder.embed_query(query) if self.embedder.enabled else None
        return rank(
            rows,
            query,
            query_vector,
            top_k=top_k or self.config.top_k,
        )

    def recent_notes(self, user_id: int, days: int = 0, *, limit: int = 6) -> list[dict]:
        """按更新时间取最近写/改过的笔记，用于“今天学了什么”这类时间问题。"""
        since = (date.today() - timedelta(days=max(0, days))).isoformat()
        rows = self.store.recent_rows(user_id, since)
        grouped: dict[int, dict] = {}
        for row in rows:
            note_id = row["note_id"]
            group = grouped.get(note_id)
            if group is None:
                group = {
                    "note_id": note_id,
                    "title": row.get("title") or "",
                    "heading": "",
                    "date": (row.get("note_updated_at") or "")[:10],
                    "text": "",
                    "score": 0.9,
                    "recent": True,
                }
                grouped[note_id] = group
            text = (row.get("text") or "").strip()
            if text and len(group["text"]) < 1200:
                group["text"] = f"{group['text']}\n{text}".strip()
        return list(grouped.values())[: max(1, limit)]

    # ------------------------------------------------------------ 问答 --

    def ask(
        self,
        user_id: int,
        question: str,
        *,
        history: list[dict] | None = None,
        note_id: int | None = None,
        mode: str = "rag",
        note_loader=None,
        todo_provider=None,
        conversation_id: int | None = None,
        save: bool = True,
    ) -> dict:
        question = (question or "").strip()
        if not question:
            raise ValueError("问题不能为空")

        conversation = self._conversation(user_id, conversation_id, create=save)
        history, summary = self._history(conversation, user_id, history)
        memories = [item["content"] for item in self.memory.memories(user_id)] if save else []
        system_extra = _system_context(memories, summary)

        # 显式记忆指令：不调用模型，直接落库并确认
        command = _memory_command(question)
        if command and save:
            kind, content = command
            if kind == "add":
                self.memory.add_memory(user_id, content)
                answer = f"好的，我记住了：{content}"
            else:
                removed = self.memory.forget(user_id, content)
                answer = f"已忘记 {removed} 条相关记忆。" if removed else "我没有找到相关记忆。"
            return self._finish(
                conversation,
                user_id,
                question,
                {
                    "answer": answer,
                    "sources": [],
                    "mode": "memory",
                    "steps": [],
                    "retrieved": 0,
                },
            )

        identity = _identity_memory(question)
        if identity and save:
            self.memory.add_memory(user_id, identity)
            memories = [item["content"] for item in self.memory.memories(user_id)]
            system_extra = _system_context(memories, summary)

        general = _is_general(question)
        personal = _is_personal(question)
        status = self.status(user_id)
        todos = _load_todos(todo_provider)
        hits = [] if general else (self.search(user_id, _retrieval_query(question, history), note_id=note_id) if status["chunks"] else [])

        # 时间范围问题（今天/昨天/最近/本周）不能只靠关键词：
        # “今天学了什么”与笔记正文几乎没有词面重叠，按更新时间直接取回。
        days = _time_range(question)
        if days is not None and not general:
            recent = self.recent_notes(user_id, days)
            if note_id is not None:
                recent = [item for item in recent if item["note_id"] == note_id]
            known = {item["note_id"] for item in hits}
            hits = recent + [item for item in hits if item["note_id"] not in known]

        # 待办只在相关问题里注入，避免给笔记问答塞无关上下文；
        # 如果笔记完全没命中，就把待办作为兜底信息。
        todo_view = [] if general else (todos if (_wants_todos(question, history) or not hits) else [])
        context, used, used_todos = _build_context(hits, todo_view)

        # 没有可用资料（或只是寒暄/算术）时，走通用对话，不再直接拒绝
        if general or (not used and not used_todos):
            return self._finish(
                conversation,
                user_id,
                question,
                self._chat_answer(question, history, system_extra, personal),
            )

        if mode == "agent" and self.chat.enabled:
            result = self._agent_answer(
                user_id,
                question,
                history,
                system_extra,
                context,
                used,
                note_loader or self.note_loader,
                used_todos,
                todos,
            )
            return self._finish(conversation, user_id, question, result)

        message = self.chat.chat(
            [
                {"role": "system", "content": SYSTEM_PROMPT + system_extra},
                *history,
                {"role": "user", "content": f"{context}\n\n【问题】{question}"},
            ],
            temperature=0.3,
        )
        sources = _sources(used) + _todo_sources(used_todos, start=len(used))
        if message and (message.get("content") or "").strip():
            content = message["content"].strip()
            result = {
                "answer": content,
                "sources": _filter_sources(sources, content),
                "mode": "api",
                "steps": [],
                "retrieved": len(hits) + len(used_todos),
            }
        else:
            result = {
                "answer": _local_answer(question, used, used_todos),
                "sources": sources,
                "mode": "local",
                "steps": [],
                "retrieved": len(hits) + len(used_todos),
            }
        return self._finish(conversation, user_id, question, result)

    def _chat_answer(self, question: str, history: list[dict], system_extra: str, personal: bool) -> dict:
        """通用对话：没有笔记/待办命中时也能正常聊天。"""
        if not self.chat.enabled:
            return {
                "answer": "我目前只能检索你的笔记和待办（未配置 DEEPSEEK_API_KEY）。配好 Key 后我就能正常聊天了。",
                "sources": [],
                "mode": "local",
                "steps": [],
                "retrieved": 0,
            }

        system = CHAT_PROMPT + system_extra
        if personal:
            system += "\n注意：用户问的可能是个人事实，但当前没有检索到任何笔记或待办；请明确说明没有记录，不要编造。"
        message = self.chat.chat(
            [{"role": "system", "content": system}, *history, {"role": "user", "content": question}],
            temperature=0.5,
            max_tokens=900,
        )
        if message and (message.get("content") or "").strip():
            return {
                "answer": message["content"].strip(),
                "sources": [],
                "mode": "chat",
                "steps": [],
                "retrieved": 0,
            }
        return {
            "answer": "这次没有生成出回答，请再试一次。",
            "sources": [],
            "mode": "local",
            "steps": [],
            "retrieved": 0,
        }

    def _conversation(self, user_id: int, conversation_id: int | None, *, create: bool):
        if conversation_id is not None:
            conversation = self.memory.get_conversation(user_id, int(conversation_id))
            if conversation is None:
                raise ValueError("会话不存在")
            return conversation
        return self.memory.create_conversation(user_id) if create else None

    def _history(self, conversation, user_id: int, client_history) -> tuple[list[dict], str]:
        if conversation is None:
            return _clean_history(client_history), ""
        rows = self.memory.messages(conversation["id"], user_id, limit=30)
        summary_upto = conversation.get("summary_upto", 0)
        history = [
            {"role": row["role"], "content": row["content"]}
            for row in rows
            if row["role"] in ("user", "assistant")
            and row["content"].strip()
            and row["id"] > summary_upto
        ]
        if not history:
            history = _clean_history(client_history)
        while history and sum(len(item["content"]) for item in history) > 4000:
            history.pop(0)
        return history, conversation.get("summary") or ""

    def _finish(self, conversation, user_id: int, question: str, result: dict) -> dict:
        if conversation is None:
            return result
        result["conversation_id"] = conversation["id"]
        try:
            self.memory.add_message(conversation["id"], user_id, "user", question)
            self.memory.add_message(
                conversation["id"],
                user_id,
                "assistant",
                result["answer"],
                mode=result.get("mode", ""),
                sources=json.dumps(result.get("sources", []), ensure_ascii=False),
            )
            self._maybe_summarize(conversation["id"], user_id)
        except Exception as exc:  # noqa: BLE001 - 记忆写入失败不影响本次回答
            logger.warning("会话保存失败：%s", exc)
        return result

    def _maybe_summarize(self, conversation_id: int, user_id: int) -> None:
        """消息超过 12 条时，把较早的对话压缩成摘要，控制上下文长度。"""
        if not self.chat.enabled:
            return
        count = self.memory.count_messages(conversation_id, user_id)
        if count < 12:
            return
        conversation = self.memory.get_conversation(user_id, conversation_id)
        rows = self.memory.messages(conversation_id, user_id, limit=200)
        if len(rows) < 8:
            return
        cutoff = rows[-6]["id"]
        fresh = [
            row
            for row in rows
            if row["id"] > conversation.get("summary_upto", 0)
            and row["id"] <= cutoff
            and row["role"] in ("user", "assistant")
        ]
        if len(fresh) < 4:
            return
        transcript = "\n".join(
            f"{'用户' if row['role'] == 'user' else '助手'}：{row['content'][:400]}" for row in fresh
        )
        message = self.chat.chat(
            [
                {"role": "system", "content": "把以下对话压缩成不超过 250 字的摘要，保留用户的事实、偏好和未完成事项，不要编造。"},
                {"role": "user", "content": transcript},
            ],
            temperature=0.2,
            max_tokens=400,
        )
        content = (message or {}).get("content", "").strip()
        if not content:
            return
        summary = (conversation.get("summary", "") + "\n" + content).strip()[-1200:]
        self.memory.update_summary(conversation_id, user_id, summary, fresh[-1]["id"])

    # ---------------------------------------------------------- 会话/记忆 API --

    def list_conversations(self, user_id: int) -> list[dict]:
        return self.memory.list_conversations(user_id)

    def conversation_detail(self, user_id: int, conversation_id: int) -> dict | None:
        conversation = self.memory.get_conversation(user_id, conversation_id)
        if conversation is None:
            return None
        messages = []
        for row in self.memory.messages(conversation_id, user_id, limit=200):
            try:
                sources = json.loads(row["sources"] or "[]")
            except json.JSONDecodeError:
                sources = []
            messages.append(
                {
                    "id": row["id"],
                    "role": row["role"],
                    "content": row["content"],
                    "mode": row["mode"],
                    "sources": sources,
                }
            )
        conversation["messages"] = messages
        return conversation

    def delete_conversation(self, user_id: int, conversation_id: int) -> bool:
        return self.memory.delete_conversation(user_id, conversation_id)

    def memories(self, user_id: int) -> list[dict]:
        return self.memory.memories(user_id)

    def add_memory(self, user_id: int, content: str) -> dict | None:
        return self.memory.add_memory(user_id, content)

    def delete_memory(self, user_id: int, memory_id: int) -> bool:
        return self.memory.delete_memory(user_id, memory_id)

    def _agent_answer(
        self,
        user_id,
        question,
        history,
        system_extra,
        context,
        used,
        note_loader,
        used_todos,
        todos,
    ) -> dict:
        registry = _SourceRegistry(used)
        for todo in used_todos:
            registry.add_todo(todo)
        steps: list[dict] = []
        messages = [
            {"role": "system", "content": AGENT_PROMPT + system_extra},
            *history,
            {"role": "user", "content": f"{context}\n\n【问题】{question}"},
        ]

        for _ in range(max(1, self.config.max_rounds)):
            message = self.chat.chat(messages, tools=TOOLS, temperature=0.2)
            if message is None:
                break

            calls = message.get("tool_calls") or []
            if not calls:
                content = (message.get("content") or "").strip()
                if content and registry.items:
                    return {
                        "answer": content,
                        "sources": _filter_sources(registry.items, content),
                        "mode": "agent",
                        "steps": steps,
                        "retrieved": len(registry.items),
                    }
                break

            messages.append(
                {"role": "assistant", "content": message.get("content") or "", "tool_calls": calls}
            )
            for call in calls:
                function = call.get("function") or {}
                name = function.get("name", "")
                try:
                    args = json.loads(function.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}

                if name == "search_notes":
                    query = str(args.get("query") or question)[:200]
                    limit = max(1, min(int(args.get("limit") or 5), 8))
                    hits = self.search(user_id, query, top_k=limit)
                    payload = []
                    for hit in hits:
                        ref = registry.add(hit, text_limit=800)
                        payload.append(
                            {
                                **registry.items[ref - 1],
                                "ref": ref,
                                "text": (hit.get("text") or "")[:800],
                            }
                        )
                    steps.append({"tool": name, "query": query, "count": len(payload)})
                    content = json.dumps(payload, ensure_ascii=False)
                elif name == "get_note":
                    content, ref = self._load_note(args.get("note_id"), registry, note_loader)
                    steps.append(
                        {"tool": name, "note_id": args.get("note_id"), "count": 1 if ref else 0}
                    )
                elif name == "list_todos":
                    selected = _filter_todos(todos, args)
                    payload = []
                    for todo in selected:
                        ref = registry.add_todo(todo)
                        payload.append({**registry.items[ref - 1], "ref": ref})
                    steps.append(
                        {
                            "tool": name,
                            "status": args.get("status") or "all",
                            "due": args.get("due") or "all",
                            "count": len(payload),
                        }
                    )
                    content = json.dumps(payload, ensure_ascii=False)
                elif name == "list_recent_notes":
                    days = max(0, min(int(args.get("days") or 0), 30))
                    limit = max(1, min(int(args.get("limit") or 6), 10))
                    items = self.recent_notes(user_id, days, limit=limit)
                    payload = []
                    for hit in items:
                        ref = registry.add(hit, text_limit=800)
                        payload.append(
                            {
                                **registry.items[ref - 1],
                                "ref": ref,
                                "text": (hit.get("text") or "")[:800],
                            }
                        )
                    steps.append({"tool": name, "days": days, "count": len(payload)})
                    content = json.dumps(payload, ensure_ascii=False)
                else:
                    content = json.dumps({"error": f"未知工具 {name}"}, ensure_ascii=False)

                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": content})

        return {
            "answer": _local_answer(question, used, used_todos),
            "sources": _sources(used) + _todo_sources(used_todos, start=len(used)),
            "mode": "local",
            "steps": steps,
            "retrieved": len(used) + len(used_todos),
        }

    def _load_note(self, note_id, registry, note_loader) -> tuple[str, int]:
        if note_loader is None:
            return json.dumps({"error": "当前模式不支持读取全文"}, ensure_ascii=False), 0
        try:
            note = note_loader(int(note_id))
        except (TypeError, ValueError):
            note = None
        if not note:
            return json.dumps({"error": "笔记不存在"}, ensure_ascii=False), 0
        ref = registry.add(
            {
                "note_id": note["id"],
                "title": note.get("title") or "",
                "heading": "",
                "text": (note.get("text") or "")[:400],
                "score": 1.0,
            },
            text_limit=400,
        )
        payload = {
            "ref": ref,
            "note_id": note["id"],
            "title": note.get("title") or "",
            "text": (note.get("text") or "")[:3000],
        }
        return json.dumps(payload, ensure_ascii=False), True


# ---------------------------------------------------------------- 工具函数 --

def _embed_input(title: str, chunk: dict) -> str:
    parts = [f"《{title}》"]
    if chunk.get("heading"):
        parts.append(chunk["heading"])
    parts.append(chunk.get("text") or "")
    return "\n".join(part for part in parts if part)


def _clean_history(history: list[dict] | None) -> list[dict]:
    if not isinstance(history, list):
        return []
    cleaned: list[dict] = []
    budget = 4000
    for message in history[-8:]:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        content = message.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        content = content.strip()[:1500]
        if not content:
            continue
        cleaned.append({"role": role, "content": content})
    while cleaned and sum(len(item["content"]) for item in cleaned) > budget:
        cleaned.pop(0)
    return cleaned


def _retrieval_query(question: str, history: list[dict]) -> str:
    """短追问时把上一轮用户问题带进检索，缓解“那它呢”这类指代。"""
    if len(question) > 24:
        return question
    last_user = next((item["content"] for item in reversed(history) if item["role"] == "user"), "")
    return f"{last_user} {question}".strip()[:200] if last_user else question


TODO_WORDS = ("待办", "任务", "截止", "逾期", "到期", "未完成", "已完成", "要做", "安排", "提醒", "还差")
TODO_TIME = ("今天", "明天", "本周", "这周", "最近", "接下来", "还有")
GREETING_RE = re.compile(
    r"^(你好|您好|hi|hello|嗨|哈喽|在吗|你是谁|你叫什么|你能做什么|你会什么|谢谢|多谢|再见|拜拜)[呀啊哦!！。.？?\s]*$",
    re.I,
)
MATH_RE = re.compile(r"^[0-9\s+\-*/().=?？×÷等于多少]+$")
PERSONAL_WORDS = (
    "我的", "我记", "我写", "我上", "我最近", "我有哪些", "我还有",
    "笔记", "待办", "任务", "截止", "帮我找", "帮我查", "总结一下我",
)
TIME_RANGES = (
    ("今天", 0),
    ("今日", 0),
    ("昨天", 1),
    ("本周", 7),
    ("这周", 7),
    ("最近", 7),
    ("这几天", 3),
    ("本月", 30),
    ("这月", 30),
)
NOTE_VERBS = ("学", "记", "写", "做", "干", "忙", "复习", "看", "读", "整理", "笔记", "研究")


def _time_range(question: str) -> int | None:
    if not any(verb in question for verb in NOTE_VERBS):
        return None
    for word, days in TIME_RANGES:
        if word in question:
            return days
    return None


def _system_context(memories: list[str], summary: str) -> str:
    # 模型不知道“今天”是哪天，必须显式给日期，否则会把今天的内容说成无法确定
    parts = [f"【当前日期】{date.today().isoformat()}"]
    if memories:
        parts.append("【长期记忆】\n" + "\n".join(f"- {item}" for item in memories))
    if summary:
        parts.append("【此前对话摘要】\n" + summary)
    return "\n\n" + "\n\n".join(parts)


def _memory_command(question: str):
    match = re.match(r"^(?:请|帮我)?记住[：:，,\s]+(.+)$", question)
    if match:
        return "add", match.group(1).strip()
    match = re.match(r"^(?:请|帮我)?忘记[：:，,\s]+(.+)$", question)
    if match:
        return "forget", match.group(1).strip()
    return None


def _identity_memory(question: str) -> str | None:
    match = re.match(r"^(?:我叫|我的名字是|叫我)(?!什么|啥|谁)([^\s，。,.!！?？]{1,20})", question)
    return f"用户的名字是{match.group(1)}" if match else None


def _is_general(question: str) -> bool:
    question = question.strip()
    if len(question) <= 20 and GREETING_RE.match(question):
        return True
    return bool(re.search(r"[+\-*/×÷]", question) and MATH_RE.match(question))


def _is_personal(question: str) -> bool:
    return any(word in question for word in PERSONAL_WORDS)


def _wants_todos(question: str, history: list[dict]) -> bool:
    text = question
    if len(question) <= 20 and history:
        last_user = next((item["content"] for item in reversed(history) if item["role"] == "user"), "")
        text = f"{last_user} {question}"
    if any(word in text for word in TODO_WORDS):
        return True
    return any(word in text for word in TODO_TIME) and any(
        verb in text for verb in ("做", "干", "忙", "安排", "完成")
    )


def _load_todos(provider) -> list[dict]:
    if provider is None:
        return []
    try:
        rows = provider() or []
    except Exception as exc:  # noqa: BLE001 - 待办读取失败不影响笔记问答
        logger.warning("待办读取失败：%s", exc)
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            todo_id = int(row.get("id"))
        except (TypeError, ValueError):
            continue
        result.append(
            {
                "id": todo_id,
                "title": str(row.get("title") or "")[:200],
                "done": bool(row.get("done")),
                "due_date": row.get("due_date"),
                "note_id": row.get("note_id"),
                "note_title": row.get("note_title") or "",
            }
        )
    return result


def _due_text(todo: dict) -> str:
    due = todo.get("due_date")
    if not due:
        return "无截止日期"
    try:
        day = date.fromisoformat(str(due))
    except ValueError:
        return f"截止 {due}"
    today = date.today()
    if todo.get("done"):
        return f"截止 {due}"
    if day < today:
        return f"截止 {due}（已逾期）"
    if day == today:
        return "今天到期"
    if day <= today + timedelta(days=7):
        return f"截止 {due}（本周）"
    return f"截止 {due}"


def _todo_line(todo: dict) -> str:
    status = "已完成" if todo.get("done") else "未完成"
    line = f"{status}：{todo['title']} · {_due_text(todo)}"
    if todo.get("note_title"):
        line += f" — 关联《{todo['note_title']}》"
    return line


def _filter_todos(todos: list[dict], args: dict) -> list[dict]:
    status = args.get("status") or "all"
    due = args.get("due") or "all"
    query = str(args.get("query") or "").strip().lower()
    try:
        limit = max(1, min(int(args.get("limit") or 10), 20))
    except (TypeError, ValueError):
        limit = 10

    today = date.today()
    selected = []
    for todo in todos:
        if status == "pending" and todo["done"]:
            continue
        if status == "done" and not todo["done"]:
            continue
        if query and query not in todo["title"].lower():
            continue
        if due != "all":
            if todo["done"] or not todo.get("due_date"):
                continue
            try:
                day = date.fromisoformat(str(todo["due_date"]))
            except ValueError:
                continue
            if due == "overdue" and day >= today:
                continue
            if due == "today" and day != today:
                continue
            if due == "week" and not (today <= day <= today + timedelta(days=7)):
                continue
        selected.append(todo)

    selected.sort(key=lambda item: (item["done"], not item.get("due_date"), item.get("due_date") or "9999"))
    return selected[:limit]


def _heading_for(title: str, heading: str) -> str:
    """标题已经包含小标题时不再重复展示（例如《操作系统 · 进程与线程》/ 进程与线程）。"""
    heading = heading or ""
    if not heading or heading == title or (title and title.endswith(heading)):
        return ""
    return heading


def _build_context(
    hits: list[dict], todos: list[dict], limit: int = 3600
) -> tuple[str, list[dict], list[dict]]:
    """编号规则：先笔记 1..n，再待办 n+1..；模型引用 [n] 能对回 sources。"""
    lines: list[str] = []
    used: list[dict] = []
    used_todos: list[dict] = []
    size = 0

    if hits:
        lines.append("【笔记片段】")
        for hit in hits:
            block = f"[{len(used) + 1}] 《{hit['title']}》"
            if hit.get("date"):
                block += f"（{hit['date']}）"
            heading = _heading_for(hit["title"], hit.get("heading"))
            if heading:
                block += f" / {heading}"
            block += f"\n{hit['text'] or '（仅标题）'}"
            if used and size + len(block) > limit:
                break
            used.append(hit)
            lines.append(block)
            size += len(block)

    if todos:
        lines.append("【待办清单】")
        for todo in todos:
            index = len(used) + len(used_todos) + 1
            block = f"[{index}] {_todo_line(todo)}"
            if used and size + len(block) > limit:
                break
            used_todos.append(todo)
            lines.append(block)
            size += len(block)

    return "\n\n".join(lines), used, used_todos


def _todo_sources(used_todos: list[dict], start: int) -> list[dict]:
    result = []
    for offset, todo in enumerate(used_todos, 1):
        result.append(
            {
                "index": start + offset,
                "kind": "todo",
                "todo_id": todo["id"],
                "title": todo["title"],
                "heading": "",
                "snippet": _todo_line(todo),
                "score": 1.0,
            }
        )
    return result


def _filter_sources(sources: list[dict], answer: str) -> list[dict]:
    """只展示答案真正引用到的来源；没写编号时保持原样。"""
    cited = {int(number) for number in re.findall(r"\[(\d+)\]", answer or "")}
    if not cited:
        return sources
    return [source for source in sources if source["index"] in cited]


def _sources(used: list[dict]) -> list[dict]:
    result = []
    for index, hit in enumerate(used, 1):
        text = (hit.get("text") or "").strip().replace("\n", " ")
        result.append(
            {
                "index": index,
                "kind": "note",
                "note_id": hit["note_id"],
                "title": hit["title"],
                "heading": _heading_for(hit["title"], hit.get("heading")),
                "snippet": text[:160] + ("…" if len(text) > 160 else ""),
                "score": hit.get("score", 0),
                "date": hit.get("date") or "",
                "recent": bool(hit.get("recent")),
            }
        )
    return result


def _local_answer(question: str, used: list[dict], used_todos: list[dict] | None = None) -> str:
    used_todos = used_todos or []
    lines = []
    if used:
        lines.append(f"按「{question}」在你的笔记里检索到 {len(used)} 段相关内容：")
        for index, hit in enumerate(used, 1):
            snippet = (hit.get("text") or "").strip().replace("\n", " ")
            if len(snippet) > 140:
                snippet = snippet[:140] + "…"
            label = f"《{hit['title']}》"
            heading = _heading_for(hit["title"], hit.get("heading"))
            if heading:
                label += f" / {heading}"
            lines.append(f"{index}. {label}\n   {snippet or '（仅标题）'}")
    if used_todos:
        if lines:
            lines.append("")
        lines.append(f"待办清单（{len(used_todos)} 项）：")
        for todo in used_todos:
            lines.append(f"- {_todo_line(todo)}")
    if not lines:
        lines.append("我在你的笔记和待办里都没有找到相关内容。")
    lines.append("\n（当前为本地检索模式：未配置大模型 Key，以上为原文摘录与待办清单，未做归纳。）")
    return "\n".join(lines)


class _SourceRegistry:
    def __init__(self, initial: list[dict] | None = None):
        self.items: list[dict] = []
        self._index: dict[tuple, int] = {}
        for hit in initial or []:
            self.add(hit)

    def add(self, hit: dict, *, text_limit: int = 160) -> int:
        key = ("note", hit["note_id"], hit.get("heading") or "", (hit.get("text") or "")[:40])
        if key in self._index:
            return self._index[key]
        index = len(self.items) + 1
        self._index[key] = index
        text = (hit.get("text") or "").strip().replace("\n", " ")
        snippet = text[:text_limit] + ("…" if len(text) > text_limit else "")
        self.items.append(
            {
                "index": index,
                "kind": "note",
                "note_id": hit["note_id"],
                "title": hit.get("title") or "",
                "heading": _heading_for(hit.get("title") or "", hit.get("heading")),
                "snippet": snippet,
                "score": hit.get("score", 0),
                "date": hit.get("date") or "",
                "recent": bool(hit.get("recent")),
            }
        )
        return index

    def add_todo(self, todo: dict) -> int:
        key = ("todo", todo["id"])
        if key in self._index:
            return self._index[key]
        index = len(self.items) + 1
        self._index[key] = index
        self.items.append(
            {
                "index": index,
                "kind": "todo",
                "todo_id": todo["id"],
                "title": todo["title"],
                "heading": "",
                "snippet": _todo_line(todo),
                "score": 1.0,
                "done": bool(todo.get("done")),
                "due_date": todo.get("due_date"),
            }
        )
        return index
