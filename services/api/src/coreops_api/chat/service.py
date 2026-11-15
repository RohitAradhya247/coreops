"""What the chat routes need, built once at startup from Settings (plan section 7).

If the chatbot can't run (no usable Anthropic key, or a chat login missing), `unavailable` says
why and /v1/chat/ask answers 503 chat_unconfigured; the rest of the API is unaffected.
"""

import threading
from dataclasses import dataclass, field
from pathlib import Path

import structlog
from sqlalchemy import Engine
from sqlalchemy.engine import make_url

from coreops_api.auth.roles import Role
from coreops_api.chat.pipeline import Deps, Models
from coreops_api.chat.scripted import scripted_reply
from coreops_api.chat.store import LlmCallRecorder
from coreops_api.config import Settings
from coreops_core.chat_access import Scope
from coreops_core.llm import AnthropicProvider, LLMClient, LLMNotConfiguredError, Provider
from coreops_core.llm.pricing import price_for
from coreops_core.llm.scripted import ScriptedProvider
from coreops_core.rag import Embedder, FastEmbedder, ModelManifest
from coreops_core.rag.manifest import MANIFEST_PATH
from coreops_core.rag.store import MIN_SIMILARITY

log = structlog.get_logger(__name__)

SCOPE_OF_ROLE = {
    Role.EXEC: Scope.EXEC,
    Role.SUPPORT: Scope.SUPPORT,
    Role.ANALYST: Scope.ANALYST,
    Role.ADMIN: Scope.ANALYST,  # admin's mart access equals analyst's
}


def libpq(url: str) -> str:
    """A SQLAlchemy psycopg URL as a libpq connection URI."""
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


@dataclass
class ChatService:
    provider: Provider | None
    unavailable: str | None
    conninfo: dict[Scope, str]
    rag_conninfo: str
    models: Models
    embedding_cache_dir: str
    test_mode: bool
    min_similarity: float = MIN_SIMILARITY
    _embedder: Embedder | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def embedder(self) -> Embedder:
        with self._lock:
            if self._embedder is None:
                self._embedder = FastEmbedder(
                    Path(self.embedding_cache_dir), ModelManifest.read(MANIFEST_PATH)
                )
            return self._embedder

    def deps(self, scope: Scope, engine: Engine) -> tuple[Deps, LlmCallRecorder]:
        assert self.provider is not None
        recorder = LlmCallRecorder(engine)
        deps = Deps(
            llm=LLMClient(self.provider, recorder),
            chat_conninfo=self.conninfo[scope],
            rag_conninfo=self.rag_conninfo,
            embedder=self.embedder,
            models=self.models,
            min_similarity=self.min_similarity,
        )
        return deps, recorder


def build_chat_service(settings: Settings) -> ChatService:
    models = Models(settings.llm_model_router, settings.llm_model_sql, settings.llm_model_answer)
    for model in (models.router, models.sql, models.answer):
        price_for(model)  # an unpriced model would make cost tracking wrong: refuse at startup
    urls = {
        Scope.EXEC: settings.chat_exec_database_url,
        Scope.SUPPORT: settings.chat_support_database_url,
        Scope.ANALYST: settings.chat_analyst_database_url,
    }
    conninfo = {s: libpq(u.get_secret_value()) for s, u in urls.items() if u is not None}
    provider: Provider | None = None
    unavailable: str | None = None
    if len(conninfo) != len(urls):
        unavailable = "a chat database login is not configured"
    elif settings.chat_scripted_llm:
        provider = ScriptedProvider(scripted_reply)
    else:
        key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        try:
            provider = AnthropicProvider(key, timeout_seconds=settings.llm_timeout_seconds)
        except LLMNotConfiguredError:
            unavailable = "ANTHROPIC_API_KEY is not set"
    log.info("chat_service", available=unavailable is None, reason=unavailable,
             test_mode=settings.chat_scripted_llm, models=models.__dict__)  # fmt: skip
    return ChatService(
        provider=provider,
        unavailable=unavailable,
        conninfo=conninfo,
        rag_conninfo=libpq(settings.database_url.get_secret_value()),
        models=models,
        embedding_cache_dir=str(settings.embedding_cache_dir),
        test_mode=settings.chat_scripted_llm,
    )
