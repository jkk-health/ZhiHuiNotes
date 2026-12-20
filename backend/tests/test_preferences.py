import copy
import pytest
from app.services.preferences_service import default_preferences

PNG='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='

def test_preferences_require_login(client):
    assert client.get('/api/preferences').status_code==401
    assert client.put('/api/preferences',json=default_preferences()).status_code==401

def test_profile_modes_and_images_round_trip(user_client):
    initial=user_client.get('/api/preferences').json
    assert initial==default_preferences()
    for mode in ['light','dark','eye','system']:
        data=copy.deepcopy(initial);data['theme']=mode;data['displayName']='小云';data['avatar']['preset']='bunny';data['avatar']['image']=PNG;data['background']['image']=PNG
        assert user_client.put('/api/preferences',json=data).json==data
        assert user_client.get('/api/preferences').json==data
    assert user_client.get('/api/auth/me').json['username']=='stu'

def test_preferences_account_isolation(app,user_client):
    data=default_preferences();data['displayName']='第一个账号';user_client.put('/api/preferences',json=data)
    other=app.test_client();other.post('/api/auth/register',json={'username':'other','password':'abc123456'})
    assert other.get('/api/preferences').json==default_preferences()
    second=default_preferences();second['theme']='dark';other.put('/api/preferences',json=second)
    assert user_client.get('/api/preferences').json==data

@pytest.mark.parametrize('path,value',[
    ('theme','unknown'),('effects','blur-everything'),('compact',1),('version',True),('displayName','x'*25),('displayName','bad\nname'),
    ('avatar.preset','invalid'),('avatar.color','url(javascript:alert(1))'),('avatar.image','data:image/svg+xml;base64,PHN2Zz4='),('avatar.image','data:image/png;base64,iQ=='),
    ('background.preset','invalid'),('background.opacity',1),('background.opacity',-1),('background.opacity',True),('background.image','https://example.com/photo.jpg'),
])
def test_invalid_preferences_preserve_saved_state(user_client,path,value):
    saved=default_preferences();saved['displayName']='保留';assert user_client.put('/api/preferences',json=saved).status_code==200
    data=copy.deepcopy(saved);parts=path.split('.');target=data
    for part in parts[:-1]:target=target[part]
    target[parts[-1]]=value
    response=user_client.put('/api/preferences',json=data)
    assert response.status_code==400 and response.json.get('error')
    assert user_client.get('/api/preferences').json==saved

def test_unknown_and_oversize_preferences(user_client):
    data=default_preferences();data['user_id']=99
    assert user_client.put('/api/preferences',json=data).status_code==400
    assert user_client.put('/api/preferences',data='x'*(2*1024*1024+1),content_type='application/json').status_code==400
    data=default_preferences();data['avatar']['image']=PNG+'A'*(160*1024)
    assert user_client.put('/api/preferences',json=data).status_code==400
