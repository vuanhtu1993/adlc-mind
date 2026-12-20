"""Router modules for the RAG API."""

import importlib
import logging

from . import llm_smoke

logger = logging.getLogger(__name__)

__all__ = ["llm_smoke"]

# Import optional routers individually so one missing heavy dependency (e.g., docling/telegram)
# never hides unrelated routers such as ping.
for _router_name in ("ping", "ask", "hybrid_search", "agentic_ask"):
    try:
        globals()[_router_name] = importlib.import_module(f".{_router_name}", __name__)
        __all__.append(_router_name)
    except ModuleNotFoundError as _exc:
        logger.warning("Optional router '%s' unavailable: %s", _router_name, _exc)
