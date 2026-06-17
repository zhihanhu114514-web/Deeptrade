from __future__ import annotations

from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="AI Trading Execution Governance Agent",
    description="LLM-ready trading execution governance with PostgreSQL persistence and Redis runtime controls.",
    version="0.2.0",
)

app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
