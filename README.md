# FinSight

FinSight is a research and compliance copilot over public SEC filings. Ask how
Apple's risk factors changed between two 10-Ks, or compare JPMorgan's and
Wells Fargo's provision for credit losses, and get a streamed answer with a
link to the filing section. Figures come from XBRL company facts. The model
does not get to invent them.

This is a portfolio system for RAG, LLM-platform, and agent work in fintech:
event-driven ingestion, hybrid retrieval, a tool-using agent with a grounding
check, a model gateway with caching and rate limits, and an eval that fails CI
when quality drops.

## Quickstart

Docker is the supported way to run it. No API key is required. Ollama serves
the planner and the answer. The default index uses deterministic hash
embeddings and a lexical reranker so the first `up` does not download
multi-gigabyte checkpoints. See [Local embeddings](#local-embeddings) to switch
on bge.

```bash
cp .env.example .env   # optional; put your email in SEC_USER_AGENT
docker compose up --build
```

| Surface | URL |
| --- | --- |
| Chat | http://localhost:3000 |
| API gateway | http://localhost:8080 |
| Jaeger | http://localhost:16686 |
| Langfuse | http://localhost:3001 |
| LiteLLM | http://localhost:4000 |

On startup the ingestion service publishes `filing.new` for AAPL, MSFT, JPM,
WFC, and BAC (10-K and 10-Q, last two years, four filings per company) and
loads their XBRL facts. The first questions are useful once
`curl localhost:8001/stats` shows chunks. SEC fair-access rules apply: the
client sends `SEC_USER_AGENT` and stays under 8 requests/second. Put a real
contact email in that header.

```bash
TOKEN=$(curl -s -X POST localhost:8080/auth/token \
  -H 'content-type: application/json' \
  -d '{"subject":"demo"}' | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

curl -N -X POST localhost:8080/api/chat/stream \
  -H "authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' \
  -d '{"message":"What was Microsoft revenue in FY2024?"}'
```

## Sample questions

* How did Apple's risk factors change between the FY2025 and FY2026 10-K?
* Compare JPMorgan's and Wells Fargo's provision for credit losses for 2023.
* What was Microsoft's revenue in FY2024?
* What credit risks does Bank of America discuss in its 10-K MD&A?
* What did Nvidia disclose about export controls in its FY2019 10-K? (refuses: not in the index)

## Architecture

```mermaid
flowchart LR
  UI[Next.js] --> GW[Spring Cloud Gateway]
  GW --> AG[LangGraph agent]
  AG --> RT[Hybrid retrieval]
  AG --> XB[XBRL in Postgres]
  AG --> LL[LiteLLM]
  LL --> OL[Ollama / OpenAI / Anthropic]
  IN[Ingestion] --> SEC[SEC EDGAR]
  IN --> RP[Redpanda]
  RP --> IN
  IN --> PG[(Postgres + pgvector)]
  RT --> PG
  XB --> PG
  GW -. otel .-> JA[Jaeger]
  AG -. otel .-> JA
  LL -. callbacks .-> LF[Langfuse]
```

A filing lands as a `filing.new` event. The consumer parses sections, chunks
them with citation metadata, embeds them, and upserts. A question is planned,
tools run, retrieved text is filtered for prompt injection, and the answer is
streamed. A post-check replaces the draft when it contains a number the tools
did not return.

Details, including the schema and the failure modes, are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Design decisions

**Hybrid search.** Filing language is full of boilerplate ("the company",
"may adversely affect") that a pure vector index treats as similar, and full
of exact tokens (CIKs, product names, "Item 1A") that a pure vector index
smears. pgvector cosine and Postgres `ts_rank_cd` are fused with reciprocal
rank fusion so neither ranking scale has to be calibrated against the other.
Filters on ticker, year, form, and section are pushed into both queries.

**XBRL for numbers.** A 10-K states the same total in the statements, the
footnotes, and MD&A, sometimes in millions. Asking a model to read the right
cell is how financial copilots hallucinate. `get_financial_metric` reads
`xbrl_facts`, which ingestion loads from the SEC companyfacts API, and the
grounding check rejects any figure that is not in that payload.

**Cheap model for the plan, strong model for the answer.** Planning is a
classification. Synthesis is the expensive call, and it is the one a user
waits on. LiteLLM gives both a stable name (`cheap`, `strong`) so the agent
does not know whether the target is Ollama, OpenAI, or Anthropic. Redis caches
identical completions. Routes carry RPM and TPM limits, and spend is stored
when `LITELLM_DATABASE_URL` is set.

**Event-driven ingestion.** Fetching a 10-K and embedding it are different
kinds of work, and EDGAR will throttle a burst. The API publishes a small
event; the consumer re-fetches and indexes. Redelivery is idempotent: chunks
for an accession are replaced, XBRL rows are upserted. Backfill is just a
publisher.

**Grounding over clever prompting.** The synthesis prompt says "only use the
evidence". That is not a control. The service drops injected chunks, refuses
when retrieval is empty, and rewrites the answer when the draft contains an
unsupported number or a comparison that drops one company's figure. The UI
shows the rewrite via an SSE `replace` event.

## Eval results

CI runs the real agent, in deterministic mode, over a 20-question fixture
index. The four RAGAS metrics are scored with a lexical judge so the job does
not need a model key and cannot pass by skipping itself. Thresholds live in
[`eval/thresholds.json`](eval/thresholds.json). Current fixture run:

| Metric | Score | Threshold |
| --- | --- | --- |
| Faithfulness | 1.00 | 0.90 |
| Answer relevancy | 0.58 | 0.45 |
| Context precision | 0.95 | 0.85 |
| Context recall | 1.00 | 0.95 |
| Refusal accuracy | 1.00 | 1.00 |

These numbers are on the fixture, not on a live EDGAR index. A lexical judge
is stricter about wording and looser about paraphrase than an LLM judge.
Running RAGAS with a judge model against a populated database is described in
[`eval/README.md`](eval/README.md).

## Local embeddings

bge-small (384 dims) and bge-reranker-base are implemented and selected by
environment. The images omit the weights unless you ask for them:

```bash
INSTALL_EMBEDDINGS=true EMBEDDING_PROVIDER=local RERANKER_PROVIDER=local \
  docker compose up --build ingestion retrieval
```

`text-embedding-3-small` is `EMBEDDING_PROVIDER=openai`. That vector is 1536
dimensions. Change `deploy/postgres/02-schema.sql`, set
`EMBEDDING_DIMENSION=1536`, and recreate the Postgres volume before ingesting.
The ingestion service will not start if the column does not match.

## Layout

| Path | What it is |
| --- | --- |
| `services/ingestion-service` | SEC client, parser, chunker, Redpanda consumer |
| `services/retrieval-service` | Hybrid search and rerank |
| `services/agent-service` | LangGraph agent, guardrails, MCP server |
| `services/llm-gateway` | LiteLLM config renderer |
| `services/api-gateway` | Java 21, Spring Cloud Gateway, JWT, rate limit, SSE |
| `services/ui` | Next.js chat |
| `eval` | Golden set and threshold test |
| `deploy/helm/finsight` | Chart for the same processes |
| `deploy/kind` | Kind notes |

## Tests

```bash
make test
```

CI (`.github/workflows/ci.yml`) runs ruff and pytest per Python service, the
golden-set eval, `mvn test`, the UI typecheck, and the Docker image builds.

## Kubernetes

Compose is the path that is meant to be started from scratch. The Helm chart
under `deploy/helm/finsight` renders one Deployment and Service per process.
`deploy/kind/README.md` is the short kind workflow, including loading the
schema into Postgres.

## Roadmap

* LLM-judged RAGAS on a populated index, next to the lexical CI gate.
* Highlight the cited span inside the filing HTML, not just link to the document.
* 8-K and DEF 14A, with a section taxonomy per form.
* Per-key budgets as LiteLLM virtual keys instead of one master key.
* A shared rate-limit store so the gateway can run more than one replica.
* Human review queue for answers the grounding check had to rewrite.
