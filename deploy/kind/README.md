# Kind

Docker Compose is the supported local path. This chart is the same topology
for a cluster: one Deployment and Service per process, images you build yourself.

```bash
kind create cluster --name finsight
docker compose build
# Tag the compose images to the names in values.yaml, then:
kind load docker-image finsight-ingestion:local --name finsight
kind load docker-image finsight-retrieval:local --name finsight
kind load docker-image finsight-agent:local --name finsight
kind load docker-image finsight-llm-gateway:local --name finsight
kind load docker-image finsight-api-gateway:local --name finsight
kind load docker-image finsight-ui:local --name finsight

helm template finsight deploy/helm/finsight | kubectl apply -f -
kubectl -n default wait --for=condition=ready pod -l app.kubernetes.io/name=postgres --timeout=180s
kubectl cp deploy/postgres/02-schema.sql $(kubectl get pod -l app.kubernetes.io/name=postgres -o jsonpath='{.items[0].metadata.name}'):/tmp/schema.sql
kubectl exec deploy/postgres -- psql -U postgres -d finsight -f /tmp/schema.sql
kubectl port-forward svc/ui 3000:3000
kubectl port-forward svc/api-gateway 8080:8080
```

The chart's agent defaults to `ANSWER_MODE=deterministic` so a cluster without
Ollama still returns cited answers from the tools. Point `LITELLM_BASE_URL` at
an in-cluster Ollama (or a hosted model) and set `ANSWER_MODE=llm` when you
want generation. Postgres in the chart does not auto-load the schema; the
`kubectl cp` step above is that load.

`helm template` is enough to review the manifests. Install Helm if you want
`helm install finsight deploy/helm/finsight` instead of piping `kubectl apply`.
