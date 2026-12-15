package com.finsight.gateway;

import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class GatewayProxyTest {

    private static final HttpServer STUB = startStub();

    @LocalServerPort
    int port;

    private WebTestClient client;

    private static HttpServer startStub() {
        try {
            HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/chat/stream", exchange -> {
                byte[] body = "event: token\ndata: {\"text\":\"hello\"}\n\n".getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().add("Content-Type", "text/event-stream");
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
                exchange.close();
            });
            server.start();
            return server;
        } catch (IOException ex) {
            throw new ExceptionInInitializerError(ex);
        }
    }

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) {
        registry.add("gateway.agent-url", () -> "http://127.0.0.1:" + STUB.getAddress().getPort());
        registry.add("gateway.retrieval-url", () -> "http://127.0.0.1:" + STUB.getAddress().getPort());
        registry.add("gateway.jwt.secret", () -> "test-secret-test-secret-test-secret");
        registry.add("gateway.dev-token-enabled", () -> "true");
        registry.add("gateway.rate-limit.requests", () -> "1000");
    }

    @BeforeEach
    void client() {
        client = WebTestClient.bindToServer()
                .baseUrl("http://127.0.0.1:" + port)
                .build();
    }

    @Test
    void missingTokenIsUnauthorized() {
        client.post()
                .uri("/api/chat/stream")
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue(Map.of("message", "hi"))
                .exchange()
                .expectStatus()
                .isUnauthorized();
    }

    @Test
    void devTokenProxiesTheSseBody() {
        String token = tokenFor("analyst");
        byte[] body = client.post()
                .uri("/api/chat/stream")
                .header("Authorization", "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue(Map.of("message", "hi"))
                .exchange()
                .expectStatus()
                .isOk()
                .expectHeader()
                .contentTypeCompatibleWith(MediaType.TEXT_EVENT_STREAM)
                .expectBody()
                .returnResult()
                .getResponseBody();
        assertTrue(new String(body, StandardCharsets.UTF_8).contains("event: token"));
    }

    @SuppressWarnings("unchecked")
    private String tokenFor(String subject) {
        Map<String, Object> body = client.post()
                .uri("/auth/token")
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue(Map.of("subject", subject))
                .exchange()
                .expectStatus()
                .isOk()
                .expectBody(Map.class)
                .returnResult()
                .getResponseBody();
        return body.get("access_token").toString();
    }
}
