import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from src.config import get_settings
from src.db.factory import make_database
from src.routers import llm_smoke
from src.services.arxiv.factory import make_arxiv_client
from src.services.cache.factory import make_cache_client
from src.services.embeddings.factory import make_embeddings_service
from src.services.langfuse.factory import make_langfuse_tracer
from src.services.ollama.factory import make_ollama_client
from src.services.opensearch.factory import make_opensearch_client

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Import ping independently so `/api/v1/health` is never hidden by unrelated optional imports.
try:
    from src.routers import ping
except ModuleNotFoundError as _exc:
    logger.warning("Full ping router unavailable (%s); lightweight /api/v1/health fallback enabled", _exc)
    ping = None

# Optional legacy RAG routers/services require heavier dependencies (docling, telegram).
# Guarding imports keeps all routes active in full Docker builds while allowing lightweight test runs.
try:
    from src.routers import agentic_ask, hybrid_search
    from src.routers.ask import ask_router, stream_router
    from src.services.pdf_parser.factory import make_pdf_parser_service
    from src.services.telegram.factory import make_telegram_service

    _LEGACY_RAG_AVAILABLE = True
except ModuleNotFoundError as _exc:
    logger.warning("Optional legacy RAG routers/services unavailable: %s", _exc)
    agentic_ask = hybrid_search = ask_router = stream_router = None
    make_pdf_parser_service = make_telegram_service = None
    _LEGACY_RAG_AVAILABLE = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan for the API.
    """
    logger.info("Starting RAG API...")

    settings = get_settings()
    app.state.settings = settings

    try:
        database = make_database()
        app.state.database = database
        logger.info("Database connected")
    except Exception as exc:
        logger.warning("Database unavailable at startup (%s) - continuing in degraded mode", type(exc).__name__)
        database = None
        app.state.database = None

    # Initialize search service
    try:
        opensearch_client = make_opensearch_client()
        app.state.opensearch_client = opensearch_client

        # Verify OpenSearch connectivity and create index if needed
        if opensearch_client.health_check():
            logger.info("OpenSearch connected successfully")

            # Setup hybrid index (supports all search types)
            setup_results = opensearch_client.setup_indices(force=False)
            if setup_results.get("hybrid_index"):
                logger.info("Hybrid index created")
            else:
                logger.info("Hybrid index already exists")

            # Get simple statistics
            try:
                stats = opensearch_client.client.count(index=opensearch_client.index_name)
                logger.info(f"OpenSearch ready: {stats['count']} documents indexed")
            except Exception:
                logger.info("OpenSearch index ready (stats unavailable)")
        else:
            logger.warning("OpenSearch connection failed - search features will be limited")
    except Exception as exc:
        logger.warning("OpenSearch unavailable at startup (%s) - continuing in degraded mode", type(exc).__name__)
        app.state.opensearch_client = None

    # Initialize other services (kept for future endpoints and notebook demos)
    app.state.arxiv_client = make_arxiv_client()
    app.state.pdf_parser = make_pdf_parser_service() if make_pdf_parser_service else None
    app.state.embeddings_service = make_embeddings_service()

    try:
        app.state.ollama_client = make_ollama_client()
    except Exception as exc:
        logger.warning("Ollama client unavailable at startup (%s)", type(exc).__name__)
        app.state.ollama_client = None

    try:
        app.state.langfuse_tracer = make_langfuse_tracer()
    except Exception as exc:
        logger.warning("Langfuse tracer unavailable at startup (%s)", type(exc).__name__)
        app.state.langfuse_tracer = None

    try:
        app.state.cache_client = make_cache_client(settings)
    except Exception as exc:
        logger.warning("Redis cache unavailable at startup (%s) - continuing without cache", type(exc).__name__)
        app.state.cache_client = None

    logger.info("Services initialization phase complete")

    # Initialize Telegram bot (Week 7)
    telegram_service = (
        make_telegram_service(
            opensearch_client=app.state.opensearch_client,
            embeddings_client=app.state.embeddings_service,
            ollama_client=app.state.ollama_client,
            cache_client=app.state.cache_client,
            langfuse_tracer=app.state.langfuse_tracer,
        )
        if make_telegram_service and app.state.opensearch_client and app.state.ollama_client
        else None
    )

    if telegram_service:
        app.state.telegram_service = telegram_service
        try:
            await telegram_service.start()
            logger.info("Telegram bot started successfully")
        except Exception as e:
            logger.error(f"Failed to start Telegram bot: {e}")
    else:
        logger.info("Telegram bot not configured - skipping initialization")

    logger.info("API ready")
    yield

    # Cleanup
    if hasattr(app.state, "telegram_service") and app.state.telegram_service:
        await app.state.telegram_service.stop()
        logger.info("Telegram bot stopped")

    if database is not None:
        database.teardown()
    logger.info("API shutdown complete")


app = FastAPI(
    title="arXiv Paper Curator API",
    description="Personal arXiv CS.AI paper curator with RAG capabilities",
    version=os.getenv("APP_VERSION", "0.1.0"),
    lifespan=lifespan,
)

# Include routers
app.include_router(llm_smoke.router)  # Dual-provider LLM smoke & external infra health
if ping is not None:
    app.include_router(ping.router, prefix="/api/v1")  # Health check endpoint
else:
    @app.get("/api/v1/health", tags=["Health"])
    async def fallback_health_check() -> dict[str, str]:
        """Lightweight health probe used when optional legacy RAG dependencies are absent."""
        return {
            "status": "ok",
            "version": app.version,
            "service_name": "rag-api",
        }

if _LEGACY_RAG_AVAILABLE:
    app.include_router(hybrid_search.router, prefix="/api/v1")  # Search chunks with BM25/hybrid
    app.include_router(ask_router, prefix="/api/v1")  # RAG question answering with LLM
    app.include_router(stream_router, prefix="/api/v1")  # Streaming RAG responses
    app.include_router(agentic_ask.router)  # Agentic RAG with intelligent retrieval


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, port=8000, host="0.0.0.0")
