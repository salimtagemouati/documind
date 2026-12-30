"""Local embeddings for private mode: runtime clients and versioned indexes."""
from app.services.embeddings.client import EmbeddingError, EmbeddingUnavailable
from app.services.embeddings.indexes import prepare_vectors, question_vector, status, store_vectors

__all__ = ["EmbeddingError", "EmbeddingUnavailable", "prepare_vectors", "question_vector", "status", "store_vectors"]
