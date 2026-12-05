"""EmbeddingGemma (google/embeddinggemma-300m) via Hugging Face.

Two backends, selected by EMBEDDING_BACKEND:
  api   - Hugging Face Inference API through huggingface_hub (needs HF_TOKEN; light Docker image)
  local - sentence-transformers on this machine (optional heavy dependency; no network at query time)

EmbeddingGemma expects task prompts, which are applied here.
"""
import asyncio
import logging

import numpy as np

from app.core.exceptions import ExternalServiceError, ServiceUnavailableError

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 768  # must match the knowledge_chunks.embedding vector(768) column
QUERY_PREFIX = "task: search result | query: "


def document_prompt(text: str, title: str | None = None) -> str:
    return f"title: {title or 'none'} | text: {text}"


def normalise(vec) -> list[float]:
    arr = np.asarray(vec, dtype=np.float32)
    if arr.ndim > 1:  # token-level output -> mean pool
        arr = arr.reshape(-1, arr.shape[-1]).mean(axis=0)
    norm = float(np.linalg.norm(arr))
    if arr.shape[0] != EMBEDDING_DIM:
        raise ExternalServiceError(f"Embedding model returned {arr.shape[0]} dimensions; expected {EMBEDDING_DIM}")
    return (arr / norm if norm else arr).tolist()


class HuggingFaceEmbeddingClient:
    dimension = EMBEDDING_DIM

    def __init__(self, model: str, token: str | None, backend: str = "api"):
        self.model, self.token, self.backend = model, token, backend
        self._api = None
        self._local = None

    # ---- backends ----
    def _api_embed(self, text: str) -> list[float]:
        if not self.token:
            raise ServiceUnavailableError("Document search is not configured: set HF_TOKEN (or EMBEDDING_BACKEND=local).")
        if self._api is None:
            from huggingface_hub import InferenceClient

            self._api = InferenceClient(model=self.model, token=self.token, timeout=60)
        try:
            return normalise(self._api.feature_extraction(text))
        except (ExternalServiceError, ServiceUnavailableError):
            raise
        except Exception as exc:
            logger.exception("Hugging Face embedding request failed")
            raise ExternalServiceError("The embedding service is temporarily unavailable.") from exc

    def _local_embed(self, texts: list[str], query: bool) -> list[list[float]]:
        if self._local is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError:
                raise ServiceUnavailableError(
                    "EMBEDDING_BACKEND=local requires: uv sync --extra local-embeddings") from None
            self._local = SentenceTransformer(self.model, token=self.token)
        enc = self._local.encode_query if query else self._local.encode_document
        return [normalise(v) for v in enc(texts)]

    # ---- public API ----
    async def embed_documents(self, texts: list[str], titles: list[str | None] | None = None) -> list[list[float]]:
        if not texts:
            return []
        if self.backend == "local":
            return await asyncio.to_thread(self._local_embed, texts, False)
        prompts = [document_prompt(t, (titles[i] if titles else None)) for i, t in enumerate(texts)]
        return [await asyncio.to_thread(self._api_embed, p) for p in prompts]

    async def embed_query(self, text: str) -> list[float]:
        if self.backend == "local":
            return (await asyncio.to_thread(self._local_embed, [text], True))[0]
        return await asyncio.to_thread(self._api_embed, QUERY_PREFIX + text)
