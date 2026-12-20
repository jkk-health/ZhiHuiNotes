"""用户课表、导入的教室占用表及收藏的完整工作区接口。"""
import json

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models import StudyWorkspace
from app.services.api_utils import ApiError, payload
from app.services.auth_service import login_required
from app.services.study_service import MAX_WORKSPACE_BYTES, empty_workspace, validate_workspace

study_bp = Blueprint("study", __name__)


@study_bp.get("/study")
@login_required
def get_workspace(user):
    row = StudyWorkspace.query.filter_by(user_id=user.id).first()
    if row is None:
        return jsonify(empty_workspace())
    try:
        state = validate_workspace(json.loads(row.state_json))
    except (ValueError, TypeError, ApiError):
        raise ApiError("已保存的课表数据无法读取，请重新导入", 500)
    return jsonify(state)


@study_bp.put("/study")
@login_required
def save_workspace(user):
    # 在解析和变更 ORM 记录前限制整份文件；验证失败不会影响已保存数据。
    if request.content_length is not None and request.content_length > MAX_WORKSPACE_BYTES:
        raise ApiError("学习工作区不能超过 4 MB")
    state = validate_workspace(payload())
    encoded = json.dumps(state, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    row = StudyWorkspace.query.filter_by(user_id=user.id).first()
    if row is None:
        row = StudyWorkspace(user_id=user.id)
        db.session.add(row)
    row.state_json = encoded
    db.session.commit()
    return jsonify(state)
