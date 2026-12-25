"""认证接口：POST /api/auth/register · /login · /logout，GET /api/auth/me。"""
from flask import Blueprint, jsonify, request

from app.services import auth_service

auth_bp = Blueprint("auth", __name__)
# 认证蓝图：统一挂在/api下，负责注册、登录、退出与登录态查询


@auth_bp.post("/auth/register")
def register():
    """注册成功即登录（201 返回用户）；重名 409；参数不合法 400。"""
    data = request.get_json(silent=True) or {}
    # 参数不合法返400；用户名已被占用时service返回None，返409
    try:
        user = auth_service.register_user(data.get("username"), data.get("password"))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    if user is None:
        return jsonify(error="用户名已被占用"), 409
    # 注册成功直接写入会话，前端无需再调一次登录
    auth_service.login_session(user)
    return jsonify(user.to_dict()), 201


@auth_bp.post("/auth/login")
def login():
    """登录成功 200；用户名或密码错误一律 401（不区分，防账号枚举）。"""
    data = request.get_json(silent=True) or {}
    # 用户名或密码错误统一返401，不区分具体原因，防止账号枚举
    username = (data.get("username") or "").strip()
    user = auth_service.authenticate(username, data.get("password"))
    if user is None:
        return jsonify(error="用户名或密码错误"), 401
    auth_service.login_session(user)
    return jsonify(user.to_dict())


@auth_bp.post("/auth/logout")
def logout():
    # 清除当前会话，前端收到成功后再跳回登录页
    auth_service.logout_session()
    return jsonify(message="已退出登录")


@auth_bp.get("/auth/me")
def me():
    """前端刷新后恢复登录态用：200 当前用户 / 401 未登录。"""
    user = auth_service.current_user()
    if user is None:
        return jsonify(error="未登录"), 401
    return jsonify(user.to_dict())
