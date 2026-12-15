package com.finsight.gateway.auth;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class JwtServiceTest {

    @Test
    void issuesATokenThatRoundTripsTheSubject() {
        JwtService jwt = new JwtService("test-secret-test-secret-test-secret", 60);
        String token = jwt.issue("analyst");
        assertEquals("analyst", jwt.subject(token));
    }

    @Test
    void rejectsAShortSecret() {
        assertThrows(IllegalArgumentException.class, () -> new JwtService("too-short", 10));
    }

    @Test
    void rejectsATamperedToken() {
        JwtService jwt = new JwtService("test-secret-test-secret-test-secret", 60);
        String token = jwt.issue("analyst") + "x";
        assertThrows(RuntimeException.class, () -> jwt.subject(token));
    }
}
