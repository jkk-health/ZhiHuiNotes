"""应用配置：从 backend/.env 读取，缺省值保证零配置可跑。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/

load_dotenv(BASE_DIR / ".env")


class Config:
    # SQLite 放 backend/app.db（演示可见、免部署数据库服务）
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'app.db'}"
    )
    # 关闭模型变更追踪，减少开销并消除多余的未使用警告
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # 会话与签名密钥；默认值仅供本地开发，正式部署时在.env覆盖
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    # FLASK_DEBUG=1时开启调试模式，默认关闭
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

    # AI：Key 为空 => AIService 直接走本地降级引擎
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    # 远程AI接口地址，默认DeepSeek官方地址，可换成兼容接口
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    # 默认模型名，可在.env用DEEPSEEK_MODEL覆盖
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
    # 单次请求体上限16MB，防止超大图片或导入文件占满内存
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    AI_TIMEOUT_SECONDS = 8  # 架构书 5.4：超时 8s 后降级
