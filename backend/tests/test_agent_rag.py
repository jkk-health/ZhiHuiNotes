"""知识 Agent 测试：切片、索引同步、无 Key 降级、向量排序、工具调用、隔离。

全部用例都显式关闭外部 Key（conftest 已覆盖），保证测试不联网。
"""
import pytest

from agent.chunking import chunk_text


def _create(client, title, html, **extra):
    response = client.post('/api/notes', json={'title': title, 'content_html': html, **extra})
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def _reset_agent(app):
    """配置变更后重建 Agent（桥按 app.extensions 缓存实例）。"""
    app.extensions.pop('zhihui_agent', None)


# ---------------------------------------------------------------- 切片 --

def test_chunking_keeps_heading_and_size():
    text = '## 第一节\n\n' + ('数据库索引与查询优化。' * 60) + '\n\n## 第二节\n\n' + ('事务隔离级别。' * 40)
    chunks = chunk_text('数据库复习', text, size=420, overlap=80, headings=['第一节', '第二节'])
    assert len(chunks) >= 3
    assert all(len(chunk['text']) <= 420 for chunk in chunks)
    assert {chunk['heading'] for chunk in chunks} == {'第一节', '第二节'}


def test_empty_note_still_has_chunk():
    chunks = chunk_text('只有标题', '')
    assert len(chunks) == 1 and chunks[0]['text'] == ''


# ---------------------------------------------------------------- 索引 --

def test_note_create_builds_index(user_client):
    _create(user_client, '数据库复习', '<h2>索引</h2><p>B+ 树可以加速范围查询。</p>')
    status = user_client.get('/api/ai/status').get_json()
    assert status['notes'] == 1
    assert status['chunks'] >= 1
    assert status['embedded'] == 0
    assert status['embedding_enabled'] is False


def test_update_refreshes_index(user_client):
    note = _create(user_client, '临时笔记', '<p>旧内容：番茄工作法。</p>')
    user_client.put(f"/api/notes/{note['id']}", json={'content_html': '<p>新内容：康奈尔笔记法。</p>'})

    new_hit = user_client.post('/api/ai/ask', json={'question': '康奈尔笔记法'}).get_json()
    old_hit = user_client.post('/api/ai/ask', json={'question': '番茄工作法'}).get_json()
    assert new_hit['sources'] and new_hit['sources'][0]['title'] == '临时笔记'
    assert old_hit['sources'] == []


def test_soft_delete_removes_chunks_and_restore_adds_back(user_client):
    note = _create(user_client, '要删除的笔记', '<p>蓝鲸计划相关内容。</p>')
    user_client.delete(f"/api/notes/{note['id']}")
    assert user_client.get('/api/ai/status').get_json()['chunks'] == 0

    user_client.post(f"/api/notes/{note['id']}/restore", json={})
    assert user_client.get('/api/ai/status').get_json()['chunks'] >= 1


def test_reindex_endpoint_rebuilds(user_client):
    _create(user_client, '笔记一', '<p>向量检索。</p>')
    _create(user_client, '笔记二', '<p>关键词检索。</p>')
    result = user_client.post('/api/ai/reindex').get_json()
    assert result['notes'] == 2
    assert result['chunks'] >= 2


# ---------------------------------------------------------------- 问答 --

def test_ask_returns_sources_without_llm(user_client):
    _create(user_client, '数据库复习', '<p>B+ 树索引加速范围查询，事务满足 ACID。</p>')
    _create(user_client, '英语单词', '<p>abandon 是放弃的意思。</p>')

    data = user_client.post('/api/ai/ask', json={'question': 'B+ 树索引有什么用？'}).get_json()
    assert data['mode'] == 'local'
    assert data['sources'][0]['title'] == '数据库复习'
    assert '本地检索' in data['answer']


def test_ask_single_note_scope(user_client):
    first = _create(user_client, '数据库复习', '<p>索引与事务。</p>')
    _create(user_client, '英语单词', '<p>索引这个中文词恰好也出现。</p>')

    data = user_client.post('/api/ai/ask', json={'question': '索引', 'note_id': first['id']}).get_json()
    assert [source['title'] for source in data['sources']] == ['数据库复习']


def test_ask_empty_question_rejected(user_client):
    response = user_client.post('/api/ai/ask', json={'question': '  '})
    assert response.status_code == 400


def test_ask_bad_mode_rejected(user_client):
    response = user_client.post('/api/ai/ask', json={'question': '你好', 'mode': 'chat'})
    assert response.status_code == 400


# ---------------------------------------------------------------- 隔离/鉴权 --

def test_search_is_user_scoped(app, user_client):
    _create(user_client, '私密笔记', '<p>蓝鲸计划只属于 stu。</p>')

    other = app.test_client()
    other.post('/api/auth/register', json={'username': 'other', 'password': 'abc123456'})
    _create(other, '另一个人的笔记', '<p>与蓝鲸无关。</p>')

    data = other.post('/api/ai/ask', json={'question': '蓝鲸计划'}).get_json()
    assert '私密笔记' not in [source['title'] for source in data['sources']]


@pytest.mark.parametrize('method,path', [
    ('get', '/api/ai/status'),
    ('post', '/api/ai/reindex'),
    ('post', '/api/ai/ask'),
])
def test_agent_endpoints_require_login(client, method, path):
    response = getattr(client, method)(path, json={'question': 'x'})
    assert response.status_code == 401


# ---------------------------------------------------------------- 向量/工具 --

def test_embedding_ranking_with_fake_vectors(app, user_client, monkeypatch):
    from agent.clients import EmbeddingClient

    app.config.update(
        EMBEDDING_API_KEY='test-key',
        EMBEDDING_MODEL='fake-embed',
        EMBEDDING_BASE_URL='https://example.invalid/v1',
    )
    _reset_agent(app)
    monkeypatch.setattr(
        EmbeddingClient,
        'embed',
        lambda self, texts: [[1.0, 0.0] if '数据库' in text else [0.0, 1.0] for text in texts],
    )

    _create(user_client, '数据库笔记', '<p>B+ 树与事务。</p>')
    _create(user_client, '英语笔记', '<p>abandon 与 banana。</p>')

    status = user_client.get('/api/ai/status').get_json()
    assert status['embedded'] == status['chunks'] == 2

    data = user_client.post('/api/ai/ask', json={'question': '数据库索引'}).get_json()
    assert data['sources'][0]['title'] == '数据库笔记'


def test_agent_tool_loop(app, user_client, monkeypatch):
    from agent.clients import ChatClient

    app.config.update(DEEPSEEK_API_KEY='test-key', DEEPSEEK_MODEL='fake-chat')
    _reset_agent(app)
    _create(user_client, '向量检索笔记', '<p>向量数据库通过余弦相似度召回片段。</p>')

    replies = [
        {
            'content': '',
            'tool_calls': [{
                'id': 'call_1',
                'type': 'function',
                'function': {'name': 'search_notes', 'arguments': '{"query": "向量检索", "limit": 3}'},
            }],
        },
        {'content': '你的笔记提到用余弦相似度召回片段 [1]。'},
    ]
    monkeypatch.setattr(ChatClient, 'chat', lambda *args, **kwargs: replies.pop(0))

    data = user_client.post(
        '/api/ai/ask', json={'question': '向量检索怎么做的？', 'mode': 'agent'}
    ).get_json()
    assert data['mode'] == 'agent'
    assert data['steps'][0]['tool'] == 'search_notes'
    assert data['steps'][0]['count'] >= 1
    assert data['sources'][0]['title'] == '向量检索笔记'


def test_no_network_when_keys_missing(app, user_client, monkeypatch):
    """无 Key 时绝不能偷偷发外部请求（离线演示底线）。"""
    import agent.clients as clients

    def boom(*args, **kwargs):
        raise AssertionError('未配置 Key 时不应调用外部服务')

    monkeypatch.setattr(clients.requests, 'post', boom)
    _create(user_client, '离线笔记', '<p>断网也要能建索引和检索。</p>')
    data = user_client.post('/api/ai/ask', json={'question': '断网'}).get_json()
    assert data['mode'] == 'local'


# ---------------------------------------------------------------- 待办 --

def _todo(client, title, **extra):
    response = client.post('/api/todos', json={'title': title, **extra})
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def test_todo_question_uses_todos_without_llm(user_client):
    from datetime import date, timedelta

    due = (date.today() + timedelta(days=1)).isoformat()
    _todo(user_client, '写完课程设计报告', due_date=due)
    _todo(user_client, '背五十个单词', done=True)

    data = user_client.post('/api/ai/ask', json={'question': '我还有哪些待办？'}).get_json()
    assert data['sources'], data
    todo_sources = [source for source in data['sources'] if source['kind'] == 'todo']
    assert {source['title'] for source in todo_sources} == {'写完课程设计报告', '背五十个单词'}
    assert '写完课程设计报告' in data['answer']


def test_todo_only_user_gets_todos(user_client):
    """没有任何笔记时，待办问题也要能用。"""
    _todo(user_client, '去取快递')

    data = user_client.post('/api/ai/ask', json={'question': '今天要做什么？'}).get_json()
    assert data['sources'][0]['kind'] == 'todo'
    assert data['sources'][0]['title'] == '去取快递'


def test_todos_are_user_scoped(app, user_client):
    _todo(user_client, '只属于 stu 的待办')

    other = app.test_client()
    other.post('/api/auth/register', json={'username': 'other2', 'password': 'abc123456'})
    data = other.post('/api/ai/ask', json={'question': '我有哪些待办？'}).get_json()
    assert data['sources'] == []


def test_agent_list_todos_tool(app, user_client, monkeypatch):
    from agent.clients import ChatClient

    app.config.update(DEEPSEEK_API_KEY='test-key', DEEPSEEK_MODEL='fake-chat')
    _reset_agent(app)
    _todo(user_client, '周五交实验报告', due_date='2026-11-20')

    replies = [
        {
            'content': '',
            'tool_calls': [{
                'id': 'call_todo',
                'type': 'function',
                'function': {'name': 'list_todos', 'arguments': '{"status": "pending"}'},
            }],
        },
        {'content': '你有一项未完成待办：周五交实验报告 [1]。'},
    ]
    monkeypatch.setattr(ChatClient, 'chat', lambda *args, **kwargs: replies.pop(0))

    data = user_client.post(
        '/api/ai/ask', json={'question': '我还有哪些没做的？', 'mode': 'agent'}
    ).get_json()
    assert data['mode'] == 'agent'
    assert data['steps'][0]['tool'] == 'list_todos'
    assert data['sources'][0]['kind'] == 'todo'
    assert data['sources'][0]['title'] == '周五交实验报告'


# ---------------------------------------------------------------- 通用对话 --

def test_general_chat_without_note_hits(app, user_client, monkeypatch):
    from agent.clients import ChatClient

    app.config.update(DEEPSEEK_API_KEY='test-key')
    _reset_agent(app)
    monkeypatch.setattr(ChatClient, 'chat', lambda *args, **kwargs: {'content': '1 + 1 = 2。'})

    data = user_client.post('/api/ai/ask', json={'question': '1+1等于多少？'}).get_json()
    assert data['mode'] == 'chat'
    assert data['answer'] == '1 + 1 = 2。'
    assert data['sources'] == []
    assert data['conversation_id']


def test_general_chat_without_key_returns_guidance(user_client):
    data = user_client.post('/api/ai/ask', json={'question': '你好'}).get_json()
    assert data['mode'] == 'local'
    assert '未配置' in data['answer']


def test_memory_command_and_injection(app, user_client, monkeypatch):
    from agent.clients import ChatClient

    app.config.update(DEEPSEEK_API_KEY='test-key')
    _reset_agent(app)

    saved = user_client.post('/api/ai/ask', json={'question': '记住：我喜欢简洁的回答'}).get_json()
    assert saved['mode'] == 'memory'
    assert '记住' in saved['answer']

    captured = {}

    def fake_chat(self, messages, **kwargs):
        captured['system'] = messages[0]['content']
        return {'content': '好的。'}

    monkeypatch.setattr(ChatClient, 'chat', fake_chat)
    user_client.post('/api/ai/ask', json={'question': '你好'})
    assert '我喜欢简洁的回答' in captured['system']


def test_conversation_persisted_and_reused(user_client):
    first = user_client.post('/api/ai/ask', json={'question': '你好'}).get_json()
    conversation_id = first['conversation_id']

    listing = user_client.get('/api/ai/conversations').get_json()['conversations']
    assert listing[0]['id'] == conversation_id
    detail = user_client.get(f'/api/ai/conversations/{conversation_id}').get_json()
    assert [message['role'] for message in detail['messages']] == ['user', 'assistant']

    second = user_client.post(
        '/api/ai/ask', json={'question': '谢谢', 'conversation_id': conversation_id}
    ).get_json()
    assert second['conversation_id'] == conversation_id
    detail = user_client.get(f'/api/ai/conversations/{conversation_id}').get_json()
    assert len(detail['messages']) == 4


def test_conversation_and_memory_are_user_scoped(app, user_client):
    conversation = user_client.post('/api/ai/ask', json={'question': '你好'}).get_json()
    memory = user_client.post('/api/ai/memory', json={'content': '只属于 stu 的记忆'})
    assert memory.status_code == 201

    other = app.test_client()
    other.post('/api/auth/register', json={'username': 'other3', 'password': 'abc123456'})
    assert other.get(f"/api/ai/conversations/{conversation['conversation_id']}").status_code == 404
    assert other.get('/api/ai/memory').get_json()['memories'] == []
    assert other.delete(f"/api/ai/memory/{memory.get_json()['id']}").status_code == 404


def test_today_question_returns_recent_notes(user_client):
    from datetime import date

    _create(user_client, '搜索二维矩阵', '<p>核心思维是把二维矩阵拉成 1 维并进行二分查找。</p>')
    data = user_client.post('/api/ai/ask', json={'question': '今天学了什么？'}).get_json()
    titles = [source['title'] for source in data['sources']]
    assert '搜索二维矩阵' in titles
    assert '搜索二维矩阵' in data['answer']
    assert data['sources'][0]['date'] == date.today().isoformat()


def test_agent_list_recent_notes_tool(app, user_client, monkeypatch):
    from agent.clients import ChatClient

    app.config.update(DEEPSEEK_API_KEY='test-key')
    _reset_agent(app)
    _create(user_client, '二分查找', '<p>今天复习了二分查找的边界条件。</p>')

    replies = [
        {
            'content': '',
            'tool_calls': [{
                'id': 'call_recent',
                'type': 'function',
                'function': {'name': 'list_recent_notes', 'arguments': '{"days": 0}'},
            }],
        },
        {'content': '今天你复习了二分查找的边界条件 [1]。'},
    ]
    monkeypatch.setattr(ChatClient, 'chat', lambda *args, **kwargs: replies.pop(0))

    data = user_client.post(
        '/api/ai/ask', json={'question': '今天学了什么？', 'mode': 'agent'}
    ).get_json()
    assert data['mode'] == 'agent'
    assert data['steps'][0]['tool'] == 'list_recent_notes'
    assert data['sources'][0]['title'] == '二分查找'


def test_memory_crud(user_client):
    created = user_client.post('/api/ai/memory', json={'content': '我在准备考研'})
    assert created.status_code == 201
    memory_id = created.get_json()['id']
    assert user_client.get('/api/ai/memory').get_json()['memories'][0]['content'] == '我在准备考研'
    assert user_client.delete(f'/api/ai/memory/{memory_id}').status_code == 200
    assert user_client.get('/api/ai/memory').get_json()['memories'] == []


def test_long_conversation_gets_summary(app, user_client, monkeypatch):
    from agent.clients import ChatClient

    app.config.update(DEEPSEEK_API_KEY='test-key')
    _reset_agent(app)

    def fake_chat(self, messages, **kwargs):
        if '压缩' in messages[0]['content']:
            return {'content': '用户在多次打招呼，偏好简洁回复。'}
        return {'content': '你好呀。'}

    monkeypatch.setattr(ChatClient, 'chat', fake_chat)

    conversation_id = None
    for _ in range(7):
        payload = {'question': '你好'}
        if conversation_id:
            payload['conversation_id'] = conversation_id
        data = user_client.post('/api/ai/ask', json=payload).get_json()
        conversation_id = data['conversation_id']

    detail = user_client.get(f'/api/ai/conversations/{conversation_id}').get_json()
    assert detail['summary']
    assert detail['summary_upto'] > 0
    assert len(detail['messages']) == 14
