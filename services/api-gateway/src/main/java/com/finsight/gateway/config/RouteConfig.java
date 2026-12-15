package com.finsight.gateway.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.cloud.gateway.route.RouteLocator;
import org.springframework.cloud.gateway.route.builder.RouteLocatorBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.reactive.CorsWebFilter;
import org.springframework.web.cors.reactive.UrlBasedCorsConfigurationSource;

@Configuration
public class RouteConfig {

    @Bean
    public RouteLocator finSightRoutes(
            RouteLocatorBuilder builder,
            @Value("${gateway.agent-url}") String agentUrl,
            @Value("${gateway.retrieval-url}") String retrievalUrl) {
        return builder.routes()
                .route("agent-chat", route -> route.path("/api/chat", "/api/chat/**")
                        .filters(filter -> filter.rewritePath("/api/(?<segment>.*)", "/${segment}"))
                        .uri(agentUrl))
                .route("retrieval-search", route -> route.path("/api/search", "/api/search/**")
                        .filters(filter -> filter.rewritePath("/api/(?<segment>.*)", "/${segment}"))
                        .uri(retrievalUrl))
                .build();
    }

    @Bean
    public CorsWebFilter corsWebFilter() {
        CorsConfiguration config = new CorsConfiguration();
        config.addAllowedOriginPattern("*");
        config.addAllowedHeader("*");
        config.addAllowedMethod("*");
        config.setAllowCredentials(false);
        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", config);
        return new CorsWebFilter(source);
    }
}
