# Retrieval service

Hybrid search over filing chunks:

1. pgvector cosine similarity (same embedding model ingestion used)
2. Postgres full-text (`ts_rank_cd` over a generated `tsvector`)
3. Reciprocal rank fusion
4. Cross-encoder rerank with `BAAI/bge-reranker-base` (sentence-transformers)

`POST /search` accepts metadata filters (ticker, fiscal year, form, section)
and returns chunks with the citation fields the agent and UI render.

Set `RERANKER_PROVIDER=overlap` and `EMBEDDING_PROVIDER=hash` to exercise the
service in CI without downloading model weights.
