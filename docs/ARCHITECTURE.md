# Architecture

FinSight answers questions about public-company filings. Narrative claims are
quoted from 10-K and 10-Q sections. Numeric claims are copied from XBRL
company facts. The model is not allowed to be the source of a figure.

## Request path

```mermaid
flowchart LR
  UI[Next.js chat] --> GW[API gateway]
  GW --> AG[Agent LangGraph]
  AG --> RT[Retrieval]
  AG --> PG[(Postgres)]
  AG --> LLM[LiteLLM proxy]
  LLM --> OL[Ollama or hosted model]
  RT --> PG
  AG -. traces .-> OT[OTel collector]
  GW -. traces .-> OT
  RT -. traces .-> OT
  LLM -. LLM traces .-> LF[Langfuse]
  OT --> JA[Jaeger]
```

1. The browser asks the gateway for a dev JWT (`POST /auth/token`) and then
   posts the question to `POST /api/chat/stream`.
2. The gateway checks the JWT, applies a per-subject sliding window, and
   proxies the SSE body without buffering it.
3. The agent plans. The cheap model is asked for a JSON tool plan. If the
   JSON is missing or names an unknown tool, the heuristic planner is used.
   That planner is what CI runs.
4. Tools execute. `search_filings` is an HTTP call to retrieval.
   `get_financial_metric` and `compare_companies` are SQL against `xbrl_facts`.
5. Retrieved chunk text is scanned for prompt-injection patterns and dropped
   when it matches. The synthesis prompt tells the model the remaining text is
   untrusted data.
6. The strong model streams tokens. After the stream, every significant number
   in the draft has to appear in the tool output. If one does not, the client
   receives a `replace` event whose body only restates the tool output.
7. If nothing was retrieved, the agent refuses.

## Ingestion

```mermaid
flowchart LR
  SEC[SEC EDGAR] --> IN[Ingestion API]
  IN -->|filing.new| RP[Redpanda]
  RP --> WK[Ingestion consumer]
  WK --> SEC
  WK --> PG[(Postgres + pgvector)]
```

`POST /backfill` (and startup, when `BACKFILL_ON_START=true`) resolves tickers
to CIKs, lists recent 10-K and 10-Q filings, and publishes one `filing.new`
event per filing plus one `xbrl.refresh` per company. The payload is metadata
only. The consumer re-fetches the primary document and the companyfacts JSON,
so a redelivery is safe and the topic stays small.

The SEC client sends `SEC_USER_AGENT` and a token bucket capped at 8 requests
per second. The published guidance is 10.

Parsing is heading-based: Item 1A, Item 7, and the other standard items are
split out of the HTML, then chunked on paragraph boundaries with overlap.
Each chunk stores ticker, CIK, form, fiscal year, section, filing URL, and a
`tsvector`. Embeddings are 384-dimensional by default. `EMBEDDING_PROVIDER`
selects hash vectors (no download), local bge-small, or OpenAI
`text-embedding-3-small`. The service refuses to start if the pgvector column
dimension does not match, because a mixed index silently returns nonsense.

## Retrieval

Hybrid search runs two queries and fuses them:

* pgvector cosine distance (`<=>`) on the query embedding
* `ts_rank_cd` over the generated `tsvector`, which is the Postgres version of
  BM25-style lexical ranking (it is not Lucene BM25; it is the same idea)

Reciprocal rank fusion with k=60 combines the lists. Metadata filters
(ticker, fiscal year, form, section) are applied inside both queries, not
after fusion, so a filtered term cannot crowd out a relevant chunk. The fused
pool is reranked by `BAAI/bge-reranker-base` when `RERANKER_PROVIDER=local`.
The compose default is a lexical overlap reranker so the stack does not have
to download the checkpoint.

## Why the numbers do not come from the model

10-K HTML tables are a bad place to read a dollar amount. The same concept
appears in the face statements, the footnotes, and MD&A, often in different
units. XBRL companyfacts is the Commission's structured version of those
numbers, with a concept, unit, period, and accession number. The metric tool
maps a phrase such as "provision for credit losses" to a short list of
concepts (`ProvisionForCreditLosses` and the older loan-loss names) and
returns the row. The synthesis prompt is told to copy those values. The
grounding check deletes the draft if it introduces any other large number.

## Model routing and cache

LiteLLM exposes two names, `cheap` and `strong`. The agent uses `cheap` only
for the planner and `strong` for the answer. Both default to
`ollama/qwen2.5:0.5b`, so a laptop with no API key still completes a chat.
Set `CHEAP_MODEL_TARGET=gpt-4o-mini` and `STRONG_MODEL_TARGET=gpt-4o` (or an
Anthropic model) and export the provider key to move a route without changing
the agent.

Redis caches exact request/response pairs. Semantic cache is opt-in
(`LITELLM_CACHE_MODE=semantic`) because it needs an embedding call. Each route
has RPM and TPM limits. When `LITELLM_DATABASE_URL` is set, LiteLLM stores
spend against the master key and can issue virtual keys with budgets.

## Traces

Python services export OTLP/HTTP to the collector, which forwards to Jaeger
(`http://localhost:16686`). The gateway uses the OpenTelemetry Java agent, so
a chat spans gateway → agent → retrieval and the LiteLLM call, as long as
W3C `traceparent` is propagated (the HTTPX and FastAPI instrumentors do this).
Langfuse is the LLM-specific trace store. It stays dark until you create a
project and put `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` in the
environment of the proxy; the callback is registered only when both are set.

## MCP

`agent-mcp` is the same image as the agent, running the official MCP Python
SDK (`MCPServer`) over SSE on port 8004. The tools are the same functions the
graph calls: `search_filings`, `get_financial_metric`, `compare_companies`.

## What is intentionally simple

* Dev JWTs are HMAC tokens from a shared secret. There is no user store.
* The rate limit is in-memory on the gateway, so it is per process.
* Hash embeddings are a real index (they are deterministic and normalized)
  but they are not a semantic model. Turn on bge-small for quality.
* The CI eval judge is lexical. It implements the four RAGAS metrics without
  calling a model, so the threshold job cannot be skipped for lack of a key.
