"""Router modules for the RAG API."""

from . import llm_smoke

__all__ = ["llm_smoke"]

# Legacy RAG routers depend on optional heavy packages (e.g., docling/pypdfium2).
# Import them when available so lightweight test environments can still import llm_smoke.
try:
    from . import ask, hybrid_search, ping

    __all__.extend(["ask", "ping", "hybrid_search"])
except ModuleNotFoundError:
    pass
