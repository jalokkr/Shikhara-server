import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.services.notifier import ConsoleNotifier, Notifier
from app.workers.overdue import run_overdue_worker


def create_app(
    settings: Settings | None = None,
    notifier: Notifier | None = None,
    start_worker: bool = True,
) -> FastAPI:
    cfg = settings or get_settings()
    active_notifier = notifier or ConsoleNotifier()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        stop_event = asyncio.Event()
        worker_task = None
        if start_worker:
            worker_task = asyncio.create_task(
                run_overdue_worker(cfg, active_notifier, stop_event)
            )
        try:
            yield
        finally:
            stop_event.set()
            if worker_task is not None:
                await worker_task

    app = FastAPI(
        title="Shikhara API",
        version="0.1.0",
        description="Offline-first trekking safety backend (Milestone 1)",
        lifespan=lifespan,
    )
    app.state.notifier = active_notifier
    app.state.push_rate_limiter = SlidingWindowRateLimiter(
        max_requests=cfg.rate_limit_push_per_minute,
        window_seconds=60,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    packs_dir = Path(cfg.static_packs_dir)
    packs_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static/packs", StaticFiles(directory=str(packs_dir)), name="static_packs")

    media_dir = Path(cfg.static_media_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static/media", StaticFiles(directory=str(media_dir)), name="static_media")

    return app


app = create_app()
