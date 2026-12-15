# Agent service

LangGraph research agent.

1. A cheap model (via the LiteLLM proxy) proposes a tool plan. If the JSON is
   unusable, a heuristic planner takes over.
2. Tools run: `search_filings` (retrieval-service), `get_financial_metric` and
   `compare_companies` (XBRL rows in Postgres). Numeric answers are never taken
   from the model.
3. Retrieved text is filtered for prompt injection.
4. A stronger model writes the answer. A grounding check refuses when there is
   no evidence and replaces the draft when it contains numbers the tools did
   not return.

The same three tools are exposed with the official MCP Python SDK
(`MCPServer`, the v2 successor of FastMCP). `python -m agent.mcp_server`
serves them over SSE on port 8004.

`POST /chat/stream` emits server-sent events: `citation`, `plan`, `token`,
`replace` (when grounding rewrites the draft), and `done`.

Set `PLANNER_MODE=heuristic` and `ANSWER_MODE=deterministic` to run without a
model. That is what the unit tests and the CI eval use.
