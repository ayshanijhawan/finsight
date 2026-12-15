"""Lexical stand-ins for the four RAGAS metrics.

CI cannot call a judge model. These functions implement the same quantities
RAGAS reports, using token overlap instead of an LLM judge:

* faithfulness — fraction of answer sentences supported by the retrieved context
* answer_relevancy — fraction of question terms that appear in the answer
* context_precision — fraction of retrieved sources that were relevant
* context_recall — fraction of relevant sources that were retrieved

``eval/README.md`` explains how to run the optional RAGAS judge when a key is set.
"""

import re

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = {
    "a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "between", "how", "did",
    "what", "was", "were", "is", "its", "their", "does", "do", "with", "from", "by", "about",
    "latest", "this", "that", "than", "into",
}


def _stem(token: str) -> str:
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokens(text: str) -> set[str]:
    return {_stem(token) for token in _TOKEN.findall(text.lower()) if token not in _STOP and len(token) > 1}


def _sentences(answer: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", answer.strip())
    kept = []
    for part in parts:
        text = part.strip().lstrip("-").strip()
        if not text or text.endswith(":"):
            continue
        if text.lower().startswith("from "):
            continue
        if len(tokens(text)) >= 3:
            kept.append(text)
    return kept


def faithfulness(answer: str, contexts: list[str]) -> float:
    sentences = _sentences(answer)
    if not sentences:
        return 0.0
    blob = tokens(" ".join(contexts))
    if not blob:
        return 0.0
    supported = 0
    for sentence in sentences:
        words = tokens(sentence)
        if not words:
            continue
        if len(words & blob) / len(words) >= 0.45:
            supported += 1
    return supported / len(sentences)


def answer_relevancy(question: str, answer: str) -> float:
    question_terms = tokens(question)
    if not question_terms:
        return 0.0
    return len(question_terms & tokens(answer)) / len(question_terms)


def context_precision(retrieved: list[str], relevant: list[str]) -> float:
    if not retrieved:
        return 1.0 if not relevant else 0.0
    relevant_set = set(relevant)
    return len([item for item in retrieved if item in relevant_set]) / len(retrieved)


def context_recall(retrieved: list[str], relevant: list[str]) -> float:
    if not relevant:
        return 1.0
    return len(set(retrieved) & set(relevant)) / len(set(relevant))
