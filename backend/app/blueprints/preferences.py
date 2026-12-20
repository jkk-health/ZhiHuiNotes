import json
from flask import Blueprint,jsonify,request
from app.extensions import db
from app.models import UserPreferences
from app.services.api_utils import ApiError,payload
from app.services.auth_service import login_required
from app.services.preferences_service import default_preferences,validate_preferences
preferences_bp=Blueprint('preferences',__name__)

@preferences_bp.get('/preferences')
@login_required
def get_preferences(user):
    row=UserPreferences.query.filter_by(user_id=user.id).first()
    return jsonify(validate_preferences(json.loads(row.state_json)) if row else default_preferences())

@preferences_bp.put('/preferences')
@login_required
def save_preferences(user):
    if request.content_length and request.content_length>2*1024*1024:raise ApiError('个性化设置不能超过2MB')
    settings=validate_preferences(payload())
    row=UserPreferences.query.filter_by(user_id=user.id).first()
    if row is None:row=UserPreferences(user_id=user.id);db.session.add(row)
    row.state_json=json.dumps(settings,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    db.session.commit()
    return jsonify(settings)
