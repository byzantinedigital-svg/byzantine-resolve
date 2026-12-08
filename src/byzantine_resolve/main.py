"""FastAPI application entry point."""

from fastapi import FastAPI

from byzantine_resolve.config import settings

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-Powered IT and Security Copilot",
    debug=settings.debug,
    docs_url=None,
    redoc_url=None,
)



@app.get("/")
def root():
    """Return basic application information."""
    return {
        "application": settings.app_name,
        "version": settings.app_version,
        "message": "Welcome to Byzantine Resolve",
        "status": "operational",
    }


@app.get("/health")
def health_check():
    """Return application health and security status."""
    return {
        "status": "healthy",
        "version": settings.app_version,
        "local_only": settings.local_only,
        "ai_provider": settings.ai_provider,
        "cloud_ai_enabled": settings.cloud_ai_enabled,
        "command_execution_enabled": settings.command_execution_enabled,
    }
