"""FastAPI 入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import config
from .api import approvals, members, meta, notify, pages, platforms, projects, revisions, targets, vehicles
from .database import engine
from .errors import AppError
from .models import Base

FRONTEND_DIST = config.BACKEND_DIR.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if config.AUTO_SEED:
        from .seed.seed import ensure_seed

        ensure_seed()
    else:
        Base.metadata.create_all(engine)
    yield


app = FastAPI(title="VD 项目管理系统", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def _handle_app_error(_request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.exception_handler(LookupError)
async def _handle_not_found(_request: Request, exc: LookupError):
    return JSONResponse(status_code=404, content={"detail": str(exc) or "资源不存在", "code": "NOT_FOUND"})


@app.exception_handler(ValueError)
async def _handle_value_error(_request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc), "code": "VALIDATION_ERROR"})


@app.exception_handler(RequestValidationError)
async def _handle_validation(_request: Request, exc: RequestValidationError):
    msgs: list[str] = []
    for err in exc.errors():
        msg = str(err.get("msg") or "参数错误")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        loc = ".".join(str(x) for x in err.get("loc", ()) if x != "body")
        msgs.append(f"{loc}: {msg}" if loc else msg)
    return JSONResponse(status_code=422, content={"detail": "; ".join(msgs), "code": "VALIDATION_ERROR"})


@app.get("/api/health")
def health():
    return {"status": "ok", "database": engine.url.render_as_string(hide_password=True)}


app.include_router(platforms.router, prefix="/api")
app.include_router(pages.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(targets.router, prefix="/api")
app.include_router(vehicles.router, prefix="/api")
app.include_router(revisions.router, prefix="/api")
app.include_router(approvals.router, prefix="/api")
app.include_router(members.router, prefix="/api")
app.include_router(notify.router, prefix="/api")
app.include_router(meta.router, prefix="/api")

# 生产模式：如果前端已构建，直接由后端托管（单端口访问）
if FRONTEND_DIST.exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
