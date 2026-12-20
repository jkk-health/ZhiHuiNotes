from datetime import timedelta
import json

import pytest
from sqlalchemy import inspect

from app.extensions import db
from app.models import Note
from app.services.flashcards import parse_timestamp, timestamp


PATH = '/api/flashcards'


def shift(value, delta):
    return (parse_timestamp(value) + delta).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def new_card(client, **fields):
    response = client.post(PATH, json={'front': '概念', 'back': '解释', **fields})
    assert response.status_code == 201
    return response.get_json()


def review_for(card, rating=3, delay=10):
    return {'rating': rating, 'last_review_at': card['due_at'],
            'due_at': shift(card['due_at'], timedelta(minutes=delay)),
            'state': 1, 'stability': 2.3, 'difficulty': 3.1, 'elapsed_days': 0,
            'scheduled_days': 0, 'learning_steps': 1, 'reps': 1, 'lapses': 0}


@pytest.mark.parametrize(('rating', 'minutes'), [(1, 1), (2, 6), (3, 10), (4, 11520)])
def test_valid_review_moves_due_date_and_removes_card_from_queue(user_client, rating, minutes):
    card = new_card(user_client)
    assert user_client.get(PATH+'?due_only=1').get_json() == [card]
    path = f"{PATH}/{card['id']}/review"
    body = review_for(card, rating, minutes)
    assert user_client.post(path, json=body).status_code == 200
    saved, = user_client.get(PATH).get_json()
    assert saved['due_at'] == body['due_at'] and saved['due_at'] > card['due_at']
    assert (saved['last_rating'], saved['reps'], saved['last_review_at']) == (rating, 1, body['last_review_at'])
    assert user_client.get(PATH+'?due_only=1').get_json() == []
    assert user_client.post(path, json=body).status_code == 409
    assert user_client.get(PATH).get_json() == [saved]


def test_review_rejects_invalid_schedule_without_partial_write(user_client):
    card = new_card(user_client)
    path = f"{PATH}/{card['id']}/review"
    body = review_for(card)
    for fields in ({'rating': True}, {'rating': 5}, {'stability': float('nan')},
                   {'difficulty': 11}, {'state': 0}, {'learning_steps': -1},
                   {'lapses': 1}, {'last_review_at': '2026-02-30T00:00:00.000Z'},
                   {'last_review_at': shift(timestamp(), timedelta(minutes=6))},
                   {'due_at': card['due_at']}):
        assert user_client.post(path, json={**body, **fields}).status_code == 400
    assert user_client.get(PATH).get_json() == [card]


def test_atomic_batch_owner_filter_and_note_deletion(user_client, client):
    assert client.get(PATH).status_code == 401
    client.post('/api/auth/register', json={'username': 'other', 'password': 'test1234'})
    note = user_client.post('/api/notes', json={'title': '来源'}).get_json()
    body = {'note_id': note['id'], 'items': [{'front': '一', 'back': '甲'}, {'front': '二', 'back': '乙'}]}
    assert user_client.post(PATH, json={**body, 'items': [body['items'][0], {'front': '坏卡'}]}).status_code == 400
    assert user_client.get(PATH).get_json() == []
    assert client.post(PATH, json=body).status_code == 404
    response = user_client.post(PATH, json=body)
    assert response.status_code == 201
    first, second = response.get_json()
    listing = f"{PATH}?note_id={note['id']}"
    assert user_client.get(listing).get_json() == [first, second]
    assert user_client.get(PATH+'?due_only=2').status_code == 400
    path = f"{PATH}/{first['id']}"
    assert client.put(path, json={'front': '篡改'}).status_code == 404
    assert client.post(path+'/review', json=review_for(first)).status_code == 404
    assert client.delete(path).status_code == 404
    assert user_client.delete(f"/api/notes/{note['id']}").status_code == 200
    saved = user_client.put(path, json={'back': '已修改'}).get_json()
    assert saved['source_note'] == {'id': note['id'], 'title': '来源', 'is_deleted': True}
    assert saved['back'] == '已修改' and saved['due_at'] == first['due_at']
    db.session.delete(db.session.get(Note, note['id']))
    db.session.commit()
    assert all(row['note_id'] is None and row['source_note'] is None for row in user_client.get(PATH).get_json())
    assert user_client.delete(path).status_code == 200
    assert [row['id'] for row in user_client.get(PATH).get_json()] == [second['id']]


def test_upgrade_creates_flashcard_table_without_rewriting_existing_notes(app, user_client):
    note = user_client.post('/api/notes', json={'title': '已有笔记', 'content_md': '正文'}).get_json()
    with db.engine.begin() as connection:
        connection.exec_driver_sql('DROP TABLE flashcard')
        schema_query = "SELECT sql FROM sqlite_master WHERE type='table' AND name='note'"
        note_schema = connection.exec_driver_sql(schema_query).scalar_one()
    before = inspect(db.engine)
    tables = set(before.get_table_names())
    result = app.test_cli_runner().invoke(args=['upgrade-db'])
    assert result.exit_code == 0, result.output
    after = inspect(db.engine)
    assert set(after.get_table_names()) - tables == {'flashcard'}
    with db.engine.connect() as connection:
        assert connection.exec_driver_sql(schema_query).scalar_one() == note_schema
    assert user_client.get(f"/api/notes/{note['id']}").get_json()['content_md'] == '正文'
    assert user_client.get(PATH).get_json() == []


def test_flashcard_preview_local_and_remote_does_not_create_cards(app, user_client, monkeypatch):
    note = user_client.post('/api/notes', json={
        'title': '数据库', 'content_html': '<h4>索引</h4><p>加快查询。</p><p>事务：原子提交。</p>',
    }).get_json()
    payload = {'note_id': note['id']}
    preview = '/api/ai/flashcards'
    expected = [{'front': '事务', 'back': '原子提交。'}, {'front': '索引', 'back': '加快查询。'}]
    local = user_client.post(preview, json=payload).get_json()
    assert local['engine'] == 'local' and local['flashcards'] == expected
    app.config['DEEPSEEK_API_KEY'] = 'synthetic-test-token'
    requests = []
    outputs = iter([{'flashcards': [{'front': ' 索引 ', 'back': '查找数据'}]}, {'flashcards': [{'front': '缺答案'}]}])

    def remote(_url, **kwargs):
        requests.append(kwargs['json'])
        response = next(outputs)

        class Reply:
            def raise_for_status(self):
                pass

            def json(self):
                return {'choices': [{'message': {'content': json.dumps(response)}}]}

        return Reply()

    monkeypatch.setattr('app.services.ai_service.requests.post', remote)
    generated = user_client.post(preview, json=payload).get_json()
    assert generated['engine'] == 'api' and generated['flashcards'] == [{'front': '索引', 'back': '查找数据'}]
    assert requests[0]['max_tokens'] == 800 and requests[0]['model'] == app.config['DEEPSEEK_MODEL']
    assert '#### 索引' in requests[0]['messages'][1]['content']
    failed = user_client.post(preview, json=payload).get_json()
    assert failed['reason'] == 'invalid_response' and failed['flashcards'] == expected
    assert user_client.get(PATH).get_json() == []
