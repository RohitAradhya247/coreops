"""Pieces every data route shares."""

from typing import Any

from coreops_api.errors import ErrorResponse

# Documented on every data route, so the OpenAPI spec lists the error shape for each status.
ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "Missing, expired or invalid token"},
    403: {"model": ErrorResponse, "description": "The role lacks the permission"},
    422: {"model": ErrorResponse, "description": "Invalid parameters"},
    503: {"model": ErrorResponse, "description": "Database or marts unavailable"},
}
NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "No such record"}
}
