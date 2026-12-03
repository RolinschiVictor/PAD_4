package com.lab3.proxy.controller;

import com.lab3.proxy.adapter.FormatAdapter;
import com.lab3.proxy.balancer.LoadBalancer;
import com.lab3.proxy.balancer.RoundRobinBalancer;
import com.lab3.proxy.cache.CacheKeyBuilder;
import com.lab3.proxy.cache.CacheService;
import com.lab3.proxy.discovery.DwInstance;
import com.lab3.proxy.discovery.ServiceDiscoveryClient;
import com.lab3.proxy.forward.RequestForwarder;
import com.lab3.proxy.metrics.MetricsCollector;
import com.lab3.proxy.priority.Priority;
import com.lab3.proxy.priority.PrioritizedRequest;
import com.lab3.proxy.priority.PriorityQueueService;
import com.lab3.proxy.resilience.CircuitBreaker;
import com.lab3.proxy.resilience.CircuitBreakerRegistry;
import com.lab3.proxy.resilience.ConcurrencyLimiter;
import com.lab3.proxy.resilience.RetryPolicy;
import com.lab3.proxy.resilience.TokenBucketRateLimiter;
import com.lab3.proxy.shard.ShardRouter; // ← import nou
import com.lab3.proxy.forward.ForwardingService;
import java.util.concurrent.CompletableFuture;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

@Slf4j
@RestController
@RequiredArgsConstructor
public class ProxyController {

    private final ServiceDiscoveryClient discoveryClient;
    private final LoadBalancer loadBalancer;
    private final RequestForwarder forwarder;
    private final CacheService cacheService;
    private final CircuitBreakerRegistry circuitBreakerRegistry;
    private final ConcurrencyLimiter concurrencyLimiter;
    private final PriorityQueueService queueService;
    private final FormatAdapter formatAdapter;
    private final MetricsCollector metricsCollector;
    private final ShardRouter shardRouter; // ← injectat
    private final ForwardingService forwardingService; // ← injectat

    private final TokenBucketRateLimiter rateLimiter = new TokenBucketRateLimiter(100, 100.0 / 60.0);

    private static final Set<String> FORWARDED_METHODS = Set.of("GET", "POST", "PUT", "PATCH", "DELETE");
    private static final Set<String> CACHEABLE_METHODS = Set.of("GET");
    private static final Set<String> WRITE_METHODS = Set.of("POST", "PUT", "PATCH", "DELETE");
    private static final Set<String> IDEMPOTENT_METHODS = Set.of("GET", "PUT", "DELETE");

    private static final long TTL_POSTS = 60;
    private static final long TTL_USERS = 300;
    private static final long TTL_DEFAULT = 60;

    private final RetryPolicy retryPolicy = new RetryPolicy(3, 100, 2000);

    // =====================================================================
    // METODA PRINCIPALĂ
    // =====================================================================
    @RequestMapping("/api/**")
    public ResponseEntity<byte[]> proxy(HttpServletRequest request) throws IOException {
        long startTime = System.currentTimeMillis();
        String method = request.getMethod();
        String path = request.getRequestURI();
        String endpointKey = method + " " + normalizePath(path);

        // 1. Metodă permisă?
        if (!FORWARDED_METHODS.contains(method)) {
            metricsCollector.record(endpointKey, System.currentTimeMillis() - startTime, 405, null);
            return ResponseEntity.status(405).build();
        }

        // 2. Rate limit
        String clientIp = getClientIp(request);
        if (!rateLimiter.tryConsume(clientIp)) {
            metricsCollector.record(endpointKey, System.currentTimeMillis() - startTime, 429, null);
            return ResponseEntity.status(429).header("Retry-After", "1").build();
        }

        // 3. Citire body + Adapter XML→JSON
        byte[] rawBody = request.getInputStream().readAllBytes();
        byte[] jsonBody = rawBody;
        String contentType = request.getContentType();
        if (contentType != null && contentType.contains("xml") && formatAdapter.isXml(rawBody)) {
            jsonBody = formatAdapter.xmlToJson(rawBody);
        }

        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.set("Accept", "application/json");

        // 4. CACHE CHECK
        String cacheKey = null;
        if (CACHEABLE_METHODS.contains(method)) {
            cacheKey = CacheKeyBuilder.build(request);
            byte[] cached = cacheService.get(cacheKey);
            if (cached != null) {
                long latency = System.currentTimeMillis() - startTime;
                metricsCollector.record(endpointKey, latency, 200, "CACHE");
                return buildResponse(cached, request, "HIT", latency, 200);
            }
        }

        // 5. SHARDING: calculează target backend pe baza userId
        String query = request.getQueryString();
        String forwardPath = query == null ? path : path + "?" + query;
        String userId = shardRouter.extractUserId(new String(jsonBody, StandardCharsets.UTF_8), query);
        String targetBackendId = null;

        // GET /api/users → broadcast la toate blocurile
        if (path.startsWith("/api/users") && "GET".equalsIgnoreCase(method)) {
            targetBackendId = null;  // broadcast
        } else if (userId != null) {
            targetBackendId = shardRouter.getBlocIdForUser(userId);
        }

        // 6. Priority Queue
        ResponseEntity<byte[]> response;
        boolean isXmlRequest = request.getHeader("Accept") != null 
                && request.getHeader("Accept").contains("xml");

        if (isXmlRequest) {
            // XML → bypass la coadă (direct)
            List<DwInstance> instances = discoveryClient.getHealthyInstances();
            response = forwardingService.forwardWithResilience(method, forwardPath, jsonBody, headers, instances,
                    IDEMPOTENT_METHODS.contains(method), targetBackendId);
        } else {
            // Normal → prin coadă
            Priority priority = Priority.fromHeader(request.getHeader("X-Priority"));
            if ("POST".equalsIgnoreCase(method)) priority = Priority.HIGH;
            PrioritizedRequest pr = new PrioritizedRequest(method, forwardPath, jsonBody, headers, priority);
            pr.setTargetBackendId(targetBackendId);  // ← adaugă asta
            queueService.enqueue(pr);

            try {
                response = pr.getResultFuture().get(10, TimeUnit.SECONDS);
            } catch (TimeoutException e) {
                metricsCollector.record(endpointKey, System.currentTimeMillis() - startTime, 503, null);
                return ResponseEntity.status(503).body("Queue timeout".getBytes());
            } catch (Exception e) {
                metricsCollector.record(endpointKey, System.currentTimeMillis() - startTime, 503, null);
                return ResponseEntity.status(503).body("Processing failed".getBytes());
            }
        }

        if (response == null) {
            metricsCollector.record(endpointKey, System.currentTimeMillis() - startTime, 503, null);
            return ResponseEntity.status(503).body("No response".getBytes());
        }

        // 7. Cache store (doar GET 2xx)
        if (CACHEABLE_METHODS.contains(method) && response.getStatusCode().is2xxSuccessful()) {
            cacheService.put(cacheKey, response.getBody(), resolveTtl(path));
        }

        // 8. Invalidate (la write)
        if (WRITE_METHODS.contains(method) && response.getStatusCode().is2xxSuccessful()) {
            invalidateRelatedCache(path);
        }

        // 9. Return
        long latency = System.currentTimeMillis() - startTime;
        int statusCode = response.getStatusCode().value();
        metricsCollector.record(endpointKey, latency, statusCode, targetBackendId);
        return buildResponse(response.getBody(), request, "MISS", latency, statusCode);
    }

    // =====================================================================
    // HELPER
    // =====================================================================
    private boolean isCircuitClosed(String backendId) {
        CircuitBreaker cb = circuitBreakerRegistry.getOrCreate(backendId);
        if (cb.getState() == CircuitBreaker.State.OPEN) {
            try { cb.acquirePermission(); return true; }
            catch (CircuitBreaker.CircuitOpenException e) { return false; }
        }
        return true;
    }

    private long resolveTtl(String path) {
        if (path.startsWith("/api/posts")) return TTL_POSTS;
        if (path.startsWith("/api/users")) return TTL_USERS;
        return TTL_DEFAULT;
    }

    private void invalidateRelatedCache(String path) {
        String listPath = path.replaceAll("/[a-f0-9]{24}.*$", "");
        cacheService.invalidate(CacheKeyBuilder.forPath(listPath));
        cacheService.invalidatePattern("GET:" + listPath + "?*");
        if (path.matches(".*[a-f0-9]{24}.*")) {
            String itemPath = path.replaceAll("(/[a-f0-9]{24}).*$", "$1");
            cacheService.invalidate(CacheKeyBuilder.forPath(itemPath));
        }
    }

    private String getClientIp(HttpServletRequest request) {
        String xff = request.getHeader("X-Forwarded-For");
        if (xff != null && !xff.isEmpty()) return xff.split(",")[0].trim();
        return request.getRemoteAddr();
    }

    private String normalizePath(String path) {
        return path.replaceAll("/[a-f0-9]{24}", "/{id}");
    }

    private ResponseEntity<byte[]> buildResponse(byte[] jsonBody, HttpServletRequest request,
                                                 String cacheStatus, long latencyMs, int statusCode) {
        byte[] finalBody = jsonBody;
        String accept = request.getHeader("Accept");
        boolean wantsXml = accept != null && accept.contains("xml");
        if (wantsXml && formatAdapter.isJson(jsonBody)) {
            finalBody = formatAdapter.jsonToXml(jsonBody);
        }
        HttpHeaders responseHeaders = new HttpHeaders();
        responseHeaders.set("X-Cache", cacheStatus);
        responseHeaders.set("X-Response-Time-Ms", String.valueOf(latencyMs));
        responseHeaders.setContentType(formatAdapter.isXml(finalBody) ? MediaType.APPLICATION_XML : MediaType.APPLICATION_JSON);
        return ResponseEntity.status(statusCode).headers(responseHeaders).body(finalBody);
    }
}
