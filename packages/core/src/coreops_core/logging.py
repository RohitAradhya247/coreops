"""Structured (JSON) logging setup, shared by the API and the pipelines.

Service code logs through structlog, never print()."""

import logging

import structlog


def configure_logging(level: str = "INFO") -> None:
    """Route structlog output to stdout as one JSON object per line."""
    logging.basicConfig(format="%(message)s", level=level.upper())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level.upper())),
        cache_logger_on_first_use=True,
    )
