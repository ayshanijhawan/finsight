#!/bin/sh
set -eu
python /app/generate_config.py /tmp/litellm.json
exec litellm --config /tmp/litellm.json --host 0.0.0.0 --port "${LITELLM_PORT:-4000}"
