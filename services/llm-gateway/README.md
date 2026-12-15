# LLM gateway

LiteLLM proxy in front of the agent. Two route names:

| Route | Used for | Default target |
| --- | --- | --- |
| `cheap` | Planning / classification | `ollama/qwen2.5:0.5b` |
| `strong` | Answer synthesis | `ollama/qwen2.5:0.5b` |

Override `CHEAP_MODEL_TARGET` and `STRONG_MODEL_TARGET`. LiteLLM reads
`OPENAI_API_KEY` and `ANTHROPIC_API_KEY` from the environment when the target
model belongs to that provider. Ollama targets get `OLLAMA_API_BASE`.

Redis caches exact completions by default (`LITELLM_CACHE_MODE=exact`). Set
`semantic` to turn on embedding similarity. Each route has RPM/TPM limits.
When `LITELLM_DATABASE_URL` is set, LiteLLM stores spend and can issue virtual
keys with budgets. Langfuse is registered as a success callback when its keys
are present.

`generate_config.py` is pure and unit-tested. The container writes
`/tmp/litellm.json` on startup. LiteLLM loads JSON config files.
