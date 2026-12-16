"""Dashboard application factory; migrate the database before launching."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from byzantine_resolve.config import settings
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.web import dashboard_router


def create_app(database_url: str | None = None) -> FastAPI:
    engine = create_database_engine(database_url or settings.database_url)

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Byzantine Resolve Dashboard",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.include_router(dashboard_router(create_session_factory(engine), settings))
    return app
