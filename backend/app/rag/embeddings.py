"""
Step 5.1 — embeddings: text → a vector (a list of 384 numbers) that captures its meaning.

Texts with similar meanings get vectors that point in similar directions, even when they share no
words: "How do I end my lease early?" lands near "Either party may terminate with two months'
notice", far from "Rent is payable on the 5th". RAG finds passages by comparing these vectors.

- The model is a Sentence Transformers model (decision D6), run on the CPU inside this process.
  Loading it takes a moment and ~100 MB of memory, so it is loaded ONCE per process (get_embedder).
- Vectors are normalised to length 1, so the cosine similarity of two vectors is simply their dot
  product: 1 = same meaning, 0 = unrelated.
- Some models are trained to see questions and passages differently: bge models want an
  instruction in front of a QUESTION (not in front of passages). QUERY_PREFIXES handles that.
- Each model reads at most `max_seq_length` tokens; anything after that is silently ignored.
  Step 5.1 measured our chunks at up to 246 tokens against all-MiniLM-L6-v2's limit of 256, so
  embed_documents() counts real tokens and logs every chunk that gets cut off.
- Offline first: a model already in the Hugging Face cache (~/.cache/huggingface) is loaded
  without contacting the internet; only a missing model is downloaded (once).
"""

from __future__ import annotations

import logging
import math
from functools import lru_cache

from app.core.config import get_settings

logger = logging.getLogger(__name__)

QUERY_PREFIXES = {
    "BAAI/bge-small-en-v1.5": "Represent this sentence for searching relevant passages: ",
    "BAAI/bge-base-en-v1.5": "Represent this sentence for searching relevant passages: ",
}


class Embedder:
    def __init__(self, model_name: str, device: str = "cpu", batch_size: int = 32):
        from sentence_transformers import SentenceTransformer  # heavy import (PyTorch): only when really needed

        try:
            self.model = SentenceTransformer(model_name, device=device, local_files_only=True)
        except OSError:  # not in the cache yet
            logger.info("Downloading embedding model %s (first use only)", model_name)
            self.model = SentenceTransformer(model_name, device=device)
        self.model_name = model_name
        self.batch_size = batch_size
        self.query_prefix = QUERY_PREFIXES.get(model_name, "")

    @property
    def dimension(self) -> int:
        return self.model.get_embedding_dimension()

    @property
    def max_tokens(self) -> int:
        return self.model.max_seq_length

    def token_count(self, text: str) -> int:
        """Real tokens as this model counts them (incl. its start/end markers)."""
        return len(self.model.tokenizer(text)["input_ids"])

    def _encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True, convert_to_numpy=True,
                                    show_progress_bar=False)
        return vectors.tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Passages (chunks) → vectors, in the same order."""
        if not texts:
            return []
        cut = [i for i, t in enumerate(texts) if self.token_count(t) > self.max_tokens]
        if cut:
            logger.warning("%d of %d passage(s) are longer than %s's %d-token limit; their ends are not embedded (indexes %s)",
                           len(cut), len(texts), self.model_name, self.max_tokens, cut[:10])
        return self._encode(texts)

    def embed_query(self, question: str) -> list[float]:
        return self._encode([self.query_prefix + question])[0]


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity. For our normalised vectors this equals the dot product."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norms = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norms if norms else 0.0


def get_embedder(model_name: str | None = None) -> Embedder:
    """One loaded model per process and model name. The name is resolved BEFORE the cache, so a changed
    EMBEDDING_MODEL is honoured (step 5.3 found the first model staying cached under the key `None`)."""
    s = get_settings()
    return _load(model_name or s.embedding_model, s.embedding_device)


@lru_cache(maxsize=4)
def _load(model_name: str, device: str) -> Embedder:
    return Embedder(model_name, device)
