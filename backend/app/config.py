"""应用配置：全部通过环境变量覆盖，默认值面向本地开发（SQLite）。"""
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
SEED_DIR = APP_DIR / "seed"


def get_database_url() -> str:
    """默认 SQLite 文件库；切 PostgreSQL 只需设置 VD_DATABASE_URL。

    例如：postgresql+psycopg://vd:vd@127.0.0.1:5432/vd
    """
    return os.getenv("VD_DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'vd.db').as_posix()}")


# 外部「平台表格结构接口」地址。为空时使用本地 fixture（与接口 v2.0 同构）。
STRUCTURE_API_URL = os.getenv("VD_STRUCTURE_API_URL", "")
STRUCTURE_API_TIMEOUT = float(os.getenv("VD_STRUCTURE_API_TIMEOUT", "15"))

# 启动时若库为空是否自动灌入目录/平台/演示数据
AUTO_SEED = os.getenv("VD_AUTO_SEED", "1") == "1"

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("VD_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]
