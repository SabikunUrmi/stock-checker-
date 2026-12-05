from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError
from app.integrations.llm.base import EmbeddingClient, LLMClient

_llm_override: LLMClient | None = None
_embedder_override: EmbeddingClient | None = None
_llm_singleton: LLMClient | None = None
_embedder_singleton: EmbeddingClient | None = None


def set_overrides(llm: LLMClient | None = None, embedder: EmbeddingClient | None = None) -> None:
    """Used by tests to inject deterministic clients. Pass nothing to clear."""
    global _llm_override, _embedder_override
    _llm_override, _embedder_override = llm, embedder


def get_llm_client() -> LLMClient:
    global _llm_singleton
    if _llm_override is not None:
        return _llm_override
    if _llm_singleton is None:
        s = get_settings()
        if not s.gemini_api_key:
            raise ServiceUnavailableError("The AI assistant is not configured: set GEMINI_API_KEY on the server.")
        from app.integrations.llm.gemini import GeminiClient

        _llm_singleton = GeminiClient(s.gemini_api_key, s.gemini_model)
    return _llm_singleton


def get_embedding_client() -> EmbeddingClient:
    global _embedder_singleton
    if _embedder_override is not None:
        return _embedder_override
    if _embedder_singleton is None:
        s = get_settings()
        from app.integrations.llm.embeddings import HuggingFaceEmbeddingClient

        _embedder_singleton = HuggingFaceEmbeddingClient(s.embedding_model, s.hf_token, s.embedding_backend)
    return _embedder_singleton
