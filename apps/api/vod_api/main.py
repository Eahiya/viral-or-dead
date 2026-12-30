from typing import Annotated

from fastapi import Depends, FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware

from vod_api.cut import router as cut_router
from vod_api.fixes import router as fixes_router
from vod_api.guard import guard
from vod_api.guard import router as guard_router
from vod_api.health import Check, HealthReport, ServiceName, get_checks, run_checks
from vod_api.results import router as results_router
from vod_api.routes import router
from vod_api.scoreboard import router as scoreboard_router
from vod_api.settings import get_settings

app = FastAPI(
    title="Viral or Dead API",
    dependencies=[Depends(guard)],
    # A public copy does not publish its list of routes.
    openapi_url=None if get_settings().app_password.get_secret_value() else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().web_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(guard_router)
app.include_router(router)
app.include_router(fixes_router)
app.include_router(cut_router)
app.include_router(results_router)
app.include_router(scoreboard_router)


@app.get("/health/live")
def live() -> dict[str, str]:
    """The process is running. Used by Docker."""
    return {"status": "ok"}


@app.get("/health")
def health(
    response: Response, checks: Annotated[dict[ServiceName, Check], Depends(get_checks)]
) -> HealthReport:
    """Every service the app depends on. Returns 503 when any of them is down."""
    report = run_checks(checks)
    if report.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report
