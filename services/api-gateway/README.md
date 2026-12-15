# API gateway

Java 21, Spring Boot 3, Spring Cloud Gateway.

* `POST /auth/token` issues a dev HMAC JWT. Disable it with `GATEWAY_DEV_TOKEN_ENABLED=false` outside local compose.
* Every other route requires `Authorization: Bearer`.
* A per-subject sliding window returns `429` after `GATEWAY_RATE_LIMIT` requests per window.
* `/api/chat/**` is proxied to the agent service, including the SSE stream (`/api/chat/stream`).
* `/api/search/**` is proxied to retrieval.
* The container attaches the OpenTelemetry Java agent and exports OTLP traces.

```bash
mvn test
mvn spring-boot:run
```
