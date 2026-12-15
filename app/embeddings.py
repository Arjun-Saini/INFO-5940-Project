"""Local text embeddings for searching course materials. The model loads once, on first use.

Download the model once, with internet access: `uv run python -m app.embeddings`
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from typing import TYPE_CHECKING

from app.config import get_settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

DIMENSIONS = 384  # chunks.embedding has the same size
# bge models are trained with this in front of queries, and nothing in front of passages.
_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class EmbeddingModelMissingError(Exception):
    """The model has not been downloaded to this machine."""


def _load(*, download: bool) -> SentenceTransformer:
    from sentence_transformers import SentenceTransformer  # slow import, so only when needed

    settings = get_settings()
    return SentenceTransformer(
        settings.embedding_model,
        revision=settings.embedding_revision,
        device="cpu",
        local_files_only=not download,
        model_kwargs={"use_safetensors": True},  # never unpickle weights (SECURITY-13)
    )


@lru_cache
def _model() -> SentenceTransformer:
    try:
        return _load(download=False)
    except OSError as exc:
        raise EmbeddingModelMissingError(
            "The embedding model isn't installed. Run: uv run python -m app.embeddings"
        ) from exc


def _embed(texts: Sequence[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors = _model().encode(list(texts), normalize_embeddings=True, show_progress_bar=False)
    return [[float(x) for x in vector] for vector in vectors]


def count_tokens(texts: Sequence[str]) -> list[int]:
    """Tokens per text, as this model counts them, without its two markers."""
    if not texts:
        return []
    encoded = _model().tokenizer(list(texts), add_special_tokens=False, verbose=False)
    return [len(ids) for ids in encoded["input_ids"]]


def embed_passages(texts: Sequence[str]) -> list[list[float]]:
    return _embed(texts)


def embed_query(text: str) -> list[float]:
    return _embed([_QUERY_INSTRUCTION + text])[0]


if __name__ == "__main__":
    _load(download=True)
