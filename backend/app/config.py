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
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

    # AI：Key 为空 => AIService 直接走本地降级引擎
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    AI_TIMEOUT_SECONDS = 8  # 架构书 5.4：超时 8s 后降级

    # ---- 知识 Agent（独立包 backend/agent） ----
    # 索引是派生数据，单独放一个 SQLite 文件，不进主库的八张表
    AGENT_INDEX_PATH = os.getenv("AGENT_INDEX_PATH", str(BASE_DIR / "agent_index.db"))
    AGENT_AUTO_INDEX = os.getenv("AGENT_AUTO_INDEX", "1") == "1"
    AGENT_CHUNK_SIZE = int(os.getenv("AGENT_CHUNK_SIZE", "420"))
    AGENT_CHUNK_OVERLAP = int(os.getenv("AGENT_CHUNK_OVERLAP", "80"))
    AGENT_TOP_K = int(os.getenv("AGENT_TOP_K", "6"))
    AGENT_MAX_ROUNDS = int(os.getenv("AGENT_MAX_ROUNDS", "4"))
    # 问答比摘要慢，单独预算；不能套用 8 秒硬超时
    AI_CHAT_TIMEOUT_SECONDS = int(os.getenv("AI_CHAT_TIMEOUT_SECONDS", "30"))

    # Embedding（OpenAI 兼容协议）；留空 => 仅关键词检索，离线可用
    EMBEDDING_API_KEY = os.getenv("EMBEDDING_API_KEY", "")
    EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "https://api.siliconflow.cn/v1")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    EMBEDDING_TIMEOUT_SECONDS = int(os.getenv("EMBEDDING_TIMEOUT_SECONDS", "20"))
    EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "16"))
