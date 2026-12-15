package com.finsight.gateway.ratelimit;

import com.finsight.gateway.auth.JwtAuthFilter;
import java.time.Clock;
import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Mono;

@Component
public class RateLimitFilter implements WebFilter, Ordered {

    private final SlidingWindowLimiter limiter;

    public RateLimitFilter(
            @Value("${gateway.rate-limit.requests:120}") int requests,
            @Value("${gateway.rate-limit.window-seconds:60}") long windowSeconds) {
        this.limiter = new SlidingWindowLimiter(requests, Duration.ofSeconds(windowSeconds), Clock.systemUTC());
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, WebFilterChain chain) {
        String path = exchange.getRequest().getPath().value();
        if (path.startsWith("/actuator/health")) {
            return chain.filter(exchange);
        }
        Object subject = exchange.getAttribute(JwtAuthFilter.SUBJECT_ATTR);
        String key = subject == null ? clientKey(exchange) : subject.toString();
        if (!limiter.allow(key)) {
            exchange.getResponse().setStatusCode(HttpStatus.TOO_MANY_REQUESTS);
            exchange.getResponse().getHeaders().add("Retry-After", "60");
            return exchange.getResponse().setComplete();
        }
        return chain.filter(exchange);
    }

    private static String clientKey(ServerWebExchange exchange) {
        if (exchange.getRequest().getRemoteAddress() == null
                || exchange.getRequest().getRemoteAddress().getAddress() == null) {
            return "anonymous";
        }
        return exchange.getRequest().getRemoteAddress().getAddress().getHostAddress();
    }

    @Override
    public int getOrder() {
        return -90;
    }
}
