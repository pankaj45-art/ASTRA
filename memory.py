"""Astra Agent — hybrid memory recall (embeddings + lexical overlap)."""
import math
import re

_STOPWORDS = {"the", "is", "a", "an", "of", "to", "in", "for", "and", "or", "on", "at", "my", "i"}


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{2,}", (text or "").lower()) if t not in _STOPWORDS}


def _lexical_score(q_tokens: set[str], text: str) -> float:
    if not q_tokens:
        return 0.0
    t_tokens = _tokens(text)
    if not t_tokens:
        return 0.0
    overlap = len(q_tokens & t_tokens)
    return overlap / math.sqrt(len(q_tokens) * len(t_tokens))


def _score_memories(qvec: list[float], db, top_k: int, owner: str,
                    query: str = "") -> list[str]:
    memories = db.all_memories(owner)
    if not memories:
        return []
    q_tokens = _tokens(query)
    scored = []
    for m in memories:
        emb = m.get("embedding")
        sim = _cosine(qvec, emb) if emb is not None else 0.0
        lex = _lexical_score(q_tokens, m["text"]) if query else 0.0
        combined = 0.7 * sim + 0.3 * lex if emb is not None else lex
        if combined > 0.12:
            scored.append((combined, m["text"]))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [text for _, text in scored[:top_k]]


async def recall_with_vec(qvec: list[float], db, top_k: int,
                          owner: str = "", query: str = "") -> list[str]:
    """Recall using an already-computed query vector + optional lexical query."""
    if not qvec and not query:
        return []
    return _score_memories(qvec, db, top_k, owner, query=query)


async def recall(query: str, db, provider, embed_model: str | None, top_k: int,
                 owner: str = "") -> list[str]:
    """Return the most relevant saved memory texts for the query."""
    qvec: list[float] = []
    if embed_model and provider is not None:
        try:
            qvec = await provider.embed(query, embed_model)
        except Exception:
            qvec = []
    return await recall_with_vec(qvec, db, top_k, owner, query=query)
