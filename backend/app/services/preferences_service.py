import base64
import re
from app.services.api_utils import ApiError

def default_preferences():
    return dict(version=1,displayName='',avatar=dict(preset='cloud',color='#c7e8d6',background='#edf5ef',image=''),background=dict(preset='mint',image='',opacity=.24),theme='light',effects='auto',compact=True)

def _object(value,keys,label):
    if not isinstance(value,dict) or set(value)!=set(keys):raise ApiError(label+'格式无效')

def _choice(value,choices,label):
    if not isinstance(value,str) or value not in choices:raise ApiError(label+'无效')
    return value

def _color(value):
    if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value):raise ApiError('头像颜色格式无效')
    return value.lower()

def _image(value,limit):
    if value=='':return ''
    if not isinstance(value,str) or len(value)>limit:raise ApiError('图片过大')
    match=re.fullmatch(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})',value)
    if not match:raise ApiError('只支持PNG、JPEG或WebP图片')
    try:data=base64.b64decode(match[2],validate=True)
    except ValueError:raise ApiError('图片数据无效')
    mime=match[1]
    if (mime=='png' and not data.startswith(b'\x89PNG\r\n\x1a\n')) or (mime=='jpeg' and not data.startswith(b'\xff\xd8\xff')) or (mime=='webp' and not (data.startswith(b'RIFF') and data[8:12]==b'WEBP')):raise ApiError('图片数据无效')
    return value

def validate_preferences(value):
    _object(value,['version','displayName','avatar','background','theme','effects','compact'],'个性化设置')
    name=value['displayName']
    if type(value['version']) is not int or value['version']!=1 or not isinstance(name,str) or len(name)>24 or re.search(r'[\x00-\x1f\x7f]',name):raise ApiError('昵称最多24个字符')
    avatar=value['avatar'];background=value['background']
    _object(avatar,['preset','color','background','image'],'头像');_object(background,['preset','image','opacity'],'背景')
    opacity=background['opacity']
    if type(opacity) not in (int,float) or not 0<=opacity<=.45:raise ApiError('背景透明度无效')
    if type(value['compact']) is not bool:raise ApiError('紧凑模式无效')
    return dict(version=1,displayName=name.strip(),avatar=dict(preset=_choice(avatar['preset'],['cloud','cat','bunny','flower'],'头像'),color=_color(avatar['color']),background=_color(avatar['background']),image=_image(avatar['image'],160*1024)),background=dict(preset=_choice(background['preset'],['mint','peach','blue','plain'],'背景'),image=_image(background['image'],1024*1024),opacity=opacity),theme=_choice(value['theme'],['light','dark','eye','system'],'主题'),effects=_choice(value['effects'],['auto','glass','lite'],'效果'),compact=value['compact'])
