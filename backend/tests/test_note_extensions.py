import base64

from sqlalchemy import inspect, text

from app.extensions import db


def create(client, title, body='', tags=()):
    response = client.post('/api/notes', json={'title': title, 'content_html': body, 'tags': list(tags)})
    assert response.status_code == 201
    return response.get_json()


def test_wikilinks_and_graph_are_private_and_skip_ambiguous_titles(user_client, client):
    target = create(user_client, '讲义')
    source = create(user_client, '课堂笔记', '<p>见 [[讲义]]、[[讲义]]、[[其他用户]]。</p>', ['课程'])
    assert user_client.post('/api/todos', json={'title': '复习', 'note_id': source['id']}).status_code == 201
    assert client.post('/api/auth/register', json={'username': 'other', 'password': 'password123'}).status_code == 201
    foreign = create(client, '其他用户')
    path = f"/api/notes/{target['id']}/backlinks"
    incoming = user_client.get(path).get_json()['incoming']
    assert [row['id'] for row in incoming] == [source['id']]
    assert '[[讲义]]' in incoming[0]['excerpt']
    assert client.get(path).status_code == 404
    graph = user_client.get('/api/notes/graph').get_json()
    assert {(node['kind'], node['label']) for node in graph['nodes']} == {
        ('note', '讲义'), ('note', '课堂笔记'), ('tag', '课程'), ('todo', '复习'),
    }
    assert {'source': f"note:{source['id']}", 'target': f"note:{target['id']}", 'kind': 'wikilink'} in graph['edges']
    assert sum(edge['kind'] == 'wikilink' for edge in graph['edges']) == 1
    assert client.get('/api/notes/graph').get_json()['nodes'][0]['target_id'] == foreign['id']
    duplicate = create(user_client, '讲义')
    outbound = f"/api/notes/{source['id']}/backlinks"
    assert user_client.get(outbound).get_json() == {
        'outgoing': [], 'incoming': [],
        'unresolved': [{'title': '讲义', 'reason': 'ambiguous'}, {'title': '其他用户', 'reason': 'missing'}],
    }
    assert user_client.delete(f"/api/notes/{duplicate['id']}").status_code == 200
    assert user_client.get(outbound).get_json()['outgoing'] == [{'id': target['id'], 'title': '讲义'}]
    assert user_client.put(f"/api/notes/{target['id']}", json={'title': '改名'}).status_code == 200
    assert user_client.get(outbound).get_json()['unresolved'][0] == {'title': '讲义', 'reason': 'missing'}


def test_revision_restore_is_reversible_and_metadata_does_not_include_content(user_client):
    note = create(user_client, '初稿', '<p>旧正文</p>', ['旧标签'])
    item_path = f"/api/notes/{note['id']}"
    history_path = item_path+'/revisions'
    assert user_client.put(item_path, json={'is_top': True}).status_code == 200
    assert user_client.put(item_path, json={'title': '初稿', 'tags':['旧标签']}).status_code == 200
    assert user_client.get(history_path).get_json() == []
    assert user_client.put(item_path, json={'title': '定稿', 'content_html': '<p>新正文</p>', 'tags': ['新标签']}).status_code == 200
    entry, = user_client.get(history_path).get_json()
    assert set(entry) == {'id', 'note_id', 'title', 'char_count', 'created_at'}
    assert entry['title'] == '初稿'
    revision_path = f"{history_path}/{entry['id']}"
    assert user_client.get(revision_path).get_json()['content_html'] == '<p>旧正文</p>'
    restored = user_client.post(revision_path+'/restore', json={}).get_json()
    assert (restored['title'], restored['content_md'], restored['tags'], restored['is_top']) == ('初稿', '旧正文', ['旧标签'], True)
    undo, old = user_client.get(history_path).get_json()
    assert undo['title'] == '定稿' and old['id'] == entry['id']
    other = create(user_client, '其他笔记')
    assert user_client.get(f"/api/notes/{other['id']}/revisions/{entry['id']}").status_code == 404
    assert user_client.delete(revision_path).status_code == 200
    assert user_client.get(revision_path).status_code == 404


def test_revision_retention_for_regular_and_large_notes(user_client):
    image = base64.b64encode(bytes(800_000)).decode('ascii')
    for label, body, limit in (('普通', '<p>普通正文</p>', 20), ('大图', f'<img src="data:image/png;base64,{image}">', 5)):
        item = create(user_client, label, body)
        path = f"/api/notes/{item['id']}"
        for number in range(limit+3):
            assert user_client.put(path, json={'title': f'{label}{number}'}).status_code == 200
        history = user_client.get(path+'/revisions').get_json()
        assert len(history) == limit
        assert [row['title'] for row in history] == [f'{label}{n}' for n in range(limit+1, 1, -1)]


def test_templates_validate_sanitize_and_respect_owner(user_client, client):
    body = {'name':'错题模板','category':'学习','content_html':'<h1>错因</h1><script>bad()</script>','tags':['复习','复习']}
    response = user_client.post('/api/templates', json=body)
    assert response.status_code == 201
    result = response.get_json()
    assert result['content_html'] == '<h1>错因</h1>' and result['tags'] == ['复习']
    path = f"/api/templates/{result['id']}"
    assert client.post('/api/auth/register', json={'username':'other','password':'password123'}).status_code == 201
    assert client.get('/api/templates').get_json() == []
    assert client.delete(path).status_code == 404
    assert user_client.put(path, json={**body, 'tags':[False]}).status_code == 400
    assert user_client.put(path, json={**body, 'name':'新版模板'}).get_json()['name'] == '新版模板'
    assert user_client.delete(path).status_code == 200
    assert user_client.get('/api/templates').get_json() == []


def test_upgrade_db_adds_only_new_tables_and_preserves_existing_note(app, user_client):
    note = create(user_client, '旧笔记', '<p>迁移前</p>')
    for name in ('note_revision', 'note_template'):
        db.session.execute(text(f'DROP TABLE {name}'))
    db.session.commit()
    before = inspect(db.engine)
    original_tables = set(before.get_table_names())
    original_columns = [column['name'] for column in before.get_columns('note')]
    result = app.test_cli_runner().invoke(args=['upgrade-db'])
    assert result.exit_code == 0, result.output
    after = inspect(db.engine)
    assert set(after.get_table_names()) - original_tables == {'note_revision', 'note_template'}
    assert [column['name'] for column in after.get_columns('note')] == original_columns
    assert user_client.get(f"/api/notes/{note['id']}").get_json() == note
