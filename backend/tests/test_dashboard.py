from datetime import date, datetime
from decimal import Decimal

from app.extensions import db
from app.models import Bill, Flashcard, Note, Todo


def local_time(utc):
    return datetime.fromisoformat(utc).astimezone().replace(tzinfo=None)


def test_search_is_private_literal_and_returns_only_six_projections(client, user_client):
    assert client.get('/api/search?q=anchor').status_code == 401
    assert client.get('/api/dashboard').status_code == 401
    client.post('/api/auth/register', json={'username': 'other', 'password': 'test1234'})
    client.post('/api/notes', json={'title': '另一个用户 ANCHOR%_'})
    note_ids = [
        user_client.post('/api/notes', json={'title': f'笔记{i}', 'content_md': 'Anchor%_ 正文'}).get_json()['id']
        for i in range(8)
    ]
    user_client.delete(f'/api/notes/{note_ids[-1]}')
    user_client.post('/api/notes', json={'title': '仅相似 AnchorXY'})
    todo = user_client.post('/api/todos', json={'title': '待办 Anchor%_'}).get_json()
    mindmap = user_client.post('/api/mindmaps', json={'title': '导图 Anchor%_', 'map_json': {
        'format': 'node_tree', 'data': {'id': 'root', 'topic': '根节点', 'children': []},
    }}).get_json()
    flashcard = user_client.post('/api/flashcards', json={'front': '卡片', 'back': 'Anchor%_ 答案'}).get_json()
    response = user_client.get('/api/search', query_string={'q': ' anchor%_ '}).get_json()
    assert response == {
        'notes': [{'id': note_ids[i], 'title': f'笔记{i}'} for i in range(6, 0, -1)],
        'todos': [{'id': todo['id'], 'title': '待办 Anchor%_'}],
        'mindmaps': [{'id': mindmap['id'], 'title': '导图 Anchor%_'}],
        'flashcards': [{'id': flashcard['id'], 'title': '卡片'}],
    }
    assert user_client.get('/api/search?q=++').get_json() == {key: [] for key in response}


def test_dashboard_uses_beijing_days_and_only_dated_activity(user_client, client, monkeypatch):
    now = '2026-12-09T16:10:00.000Z'
    monkeypatch.setattr('app.blueprints.dashboard.timestamp', lambda: now)
    note = user_client.post('/api/notes', json={'title': '可见', 'content_md': '记录🙂'}).get_json()
    user_id = note['user_id']
    db.session.get(Note, note['id']).updated_at = local_time('2026-12-09T16:03:00+00:00')
    client.post('/api/auth/register', json={'username': 'other', 'password': 'test1234'})
    client.post('/api/notes', json={'title': '其他用户'})
    db.session.add_all([
        Note(user_id=user_id, title='回收站', content_md='不统计', is_deleted=True,
             updated_at=local_time('2026-12-09T16:08:00+00:00')),
        Todo(user_id=user_id, title='过期', due_date=date(2026, 12, 9),
             created_at=local_time('2026-12-09T15:59:00+00:00')),
        Todo(user_id=user_id, title='已完成', done=True,
             created_at=local_time('2026-12-09T16:01:00+00:00')),
        Todo(user_id=user_id, title='早于窗口', done=True,
             created_at=local_time('2026-09-11T15:59:00+00:00')),
        Flashcard(user_id=user_id, front='到期卡', back='正文', due_at=now, created_at=now, updated_at=now,
                  last_review_at='2026-12-09T16:04:00.000Z'),
        Bill(user_id=user_id, type='收', amount=Decimal('12.34'), bill_date=date(2026, 12, 1)),
        Bill(user_id=user_id, type='支', amount=Decimal('2.30'), bill_date=date(2026, 12, 10)),
        Bill(user_id=user_id, type='支', amount=Decimal('100.00'), bill_date=date(2026, 11, 30)),
    ])
    db.session.commit()
    result = user_client.get('/api/dashboard').get_json()
    assert result['counts'] == {'notes': 1, 'characters': 3, 'open_todos': 1,
                                'overdue_todos': 1, 'due_flashcards': 1, 'mindmaps': 0}
    assert len(result['heatmap']) == 90
    assert result['heatmap'][0] == {'date': '2026-09-12', 'count': 0}
    assert result['heatmap'][-2:] == [{'date': '2026-12-09', 'count': 1}, {'date': '2026-12-10', 'count': 3}]
    assert result['month_bill'] == {'month': '2026-12', 'income': 12.34, 'expense': 2.3, 'balance': 10.04}
    assert result['recent_notes'] == [{'id': note['id'], 'title': '可见', 'updated_at': '2026-12-09T16:03:00.000Z'}]
