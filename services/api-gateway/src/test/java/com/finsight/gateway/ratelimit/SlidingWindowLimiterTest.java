package com.finsight.gateway.ratelimit;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;

class SlidingWindowLimiterTest {

    @Test
    void blocksOnceTheWindowIsFullAndAllowsAgainAfterItSlides() {
        MutableClock clock = new MutableClock(Instant.parse("2024-01-01T00:00:00Z"));
        SlidingWindowLimiter limiter = new SlidingWindowLimiter(2, Duration.ofSeconds(10), clock);

        assertTrue(limiter.allow("demo"));
        assertTrue(limiter.allow("demo"));
        assertFalse(limiter.allow("demo"));

        clock.advance(Duration.ofSeconds(10));
        assertTrue(limiter.allow("demo"));
    }

    @Test
    void keysAreIndependent() {
        SlidingWindowLimiter limiter =
                new SlidingWindowLimiter(1, Duration.ofMinutes(1), Clock.fixed(Instant.EPOCH, ZoneOffset.UTC));
        assertTrue(limiter.allow("a"));
        assertFalse(limiter.allow("a"));
        assertTrue(limiter.allow("b"));
    }

    private static final class MutableClock extends Clock {
        private Instant now;

        private MutableClock(Instant now) {
            this.now = now;
        }

        void advance(Duration duration) {
            now = now.plus(duration);
        }

        @Override
        public ZoneOffset getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(java.time.ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }
    }
}
