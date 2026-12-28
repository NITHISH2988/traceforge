"""Tiny in-memory retrieval step used by the demo agent."""

from __future__ import annotations

DOCUMENTS = [
    {
        "id": "policy-status",
        "text": "Order status values are pending, processing, shipped, delayed, delivered, and cancelled.",
    },
    {
        "id": "policy-stale",
        "text": "Treat an order payload as stale when updated_at is older than 24 hours or the stale flag is set.",
    },
    {
        "id": "policy-support",
        "text": "If the order service is unavailable, tell the customer the status could not be confirmed.",
    },
    {
        "id": "faq-1001",
        "text": "ORD-1001 is a keyboard shipment handled by the south warehouse.",
    },
]


def retrieve(query: str, *, k: int = 2) -> list[dict[str, str]]:
    terms = {token.lower() for token in query.replace("?", " ").split() if token}
    scored: list[tuple[int, dict[str, str]]] = []
    for doc in DOCUMENTS:
        haystack = doc["text"].lower()
        score = sum(1 for term in terms if term in haystack)
        scored.append((score, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [doc for score, doc in scored[:k] if score > 0] or DOCUMENTS[:k]
