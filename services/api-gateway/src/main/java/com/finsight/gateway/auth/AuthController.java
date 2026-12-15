package com.finsight.gateway.auth;

import java.util.Map;
import java.util.regex.Pattern;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class AuthController {

    private static final Pattern SUBJECT = Pattern.compile("[A-Za-z0-9_.:@-]{1,80}");

    private final JwtService jwt;
    private final boolean devTokenEnabled;

    public AuthController(JwtService jwt, @Value("${gateway.dev-token-enabled:true}") boolean devTokenEnabled) {
        this.jwt = jwt;
        this.devTokenEnabled = devTokenEnabled;
    }

    @PostMapping("/auth/token")
    public ResponseEntity<Map<String, Object>> token(@RequestBody(required = false) Map<String, String> body) {
        if (!devTokenEnabled) {
            return ResponseEntity.notFound().build();
        }
        String subject = body == null ? "demo" : body.getOrDefault("subject", "demo");
        if (!SUBJECT.matcher(subject).matches()) {
            return ResponseEntity.badRequest().body(Map.of("error", "invalid subject"));
        }
        return ResponseEntity.ok(Map.of(
                "access_token", jwt.issue(subject),
                "token_type", "Bearer",
                "expires_in", jwt.ttlSeconds()));
    }
}
