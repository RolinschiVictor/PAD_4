package com.lab3.proxy.shard;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;

@Slf4j
@Component
public class ShardRouter {

    public static final int SHARD_COUNT = 3;
    private final ObjectMapper json = new ObjectMapper();

    public int getShardIndex(String userId) {
        if (userId == null || userId.isEmpty()) {
            return (int) (System.nanoTime() % SHARD_COUNT);
        }
        return Math.abs(userId.hashCode() % SHARD_COUNT);
    }

    public String getBlocIdForUser(String userId) {
        if (userId == null || userId.isEmpty()) {
            return null;  // fallback: broadcast
        }
        return Integer.toString(getShardIndex(userId) + 1);
    }

    public String extractUserId(String body, String queryString) {
        if (queryString != null) {
            for (String param : queryString.split("&")) {
                if (param.startsWith("userId=")) {
                    try {
                        return URLDecoder.decode(param.substring("userId=".length()), StandardCharsets.UTF_8);
                    } catch (IllegalArgumentException e) {
                        return null;
                    }
                }
            }
        }
        if (body == null || body.isBlank()) return null;
        try {
            var userId = json.readTree(body).path("userId");
            return userId.isTextual() ? userId.textValue() : null;
        } catch (JsonProcessingException e) {
            return null; // DW returns the HTTP validation error for the malformed body.
        }
    }
}
