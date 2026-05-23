from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from prometheus_fastapi_instrumentator import Instrumentator
from fastapi import Depends, Response

# ── Custom business metrics ──────────────────────────────────────
crud_ops_total = Counter(
    "habitpet_crud_ops_total",
    "Total CRUD operations",
    ["table", "operation"],
)

habits_active = Gauge(
    "habitpet_habits_active_total",
    "Active (non-archived) habits",
)

users_total_gauge = Gauge(
    "habitpet_users_total",
    "Total registered users",
)

_EXCLUDED_PATHS = [r".*\/metrics$", r".*\/health.*", r".*\/docs.*", r".*\/openapi.*"]


def setup_metrics(app) -> None:
    Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        excluded_handlers=_EXCLUDED_PATHS,
    ).instrument(app)

    # Register /metrics manually with admin auth instead of using .expose(),
    # so Prometheus scraping requires the same Basic Auth as the admin panel.
    from app.dependencies.admin_auth import require_admin

    @app.get("/metrics", include_in_schema=False)
    async def metrics_endpoint(_: None = Depends(require_admin)) -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
