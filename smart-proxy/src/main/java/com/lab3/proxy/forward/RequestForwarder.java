package com.lab3.proxy.forward;

import com.lab3.proxy.discovery.DwInstance;
import lombok.extern.slf4j.Slf4j;
import org.apache.hc.client5.http.config.RequestConfig;
import org.apache.hc.client5.http.impl.classic.CloseableHttpClient;
import org.apache.hc.client5.http.impl.classic.HttpClients;
import org.apache.hc.core5.util.Timeout;
import org.springframework.http.*;
import org.springframework.http.client.HttpComponentsClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestTemplate;

import java.net.URI;

@Slf4j
@Component
public class RequestForwarder {

    private final RestTemplate restTemplate;

    public RequestForwarder() {
        RequestConfig requestConfig = RequestConfig.custom()
                .setConnectTimeout(Timeout.ofSeconds(2))
                .setConnectionRequestTimeout(Timeout.ofSeconds(2))
                .setResponseTimeout(Timeout.ofSeconds(3))
                .build();

        CloseableHttpClient httpClient = HttpClients.custom()
                .setDefaultRequestConfig(requestConfig)
                .build();

        HttpComponentsClientHttpRequestFactory factory =
                new HttpComponentsClientHttpRequestFactory(httpClient);

        this.restTemplate = new RestTemplate(factory);
    }

    public ResponseEntity<byte[]> forward(DwInstance instance,
                                          String method,
                                          String path,
                                          byte[] body,
                                          HttpHeaders incomingHeaders) {
        String targetUrl = instance.getUrl() + path;

        HttpHeaders headers = new HttpHeaders();
        if (incomingHeaders.getContentType() != null) {
            headers.setContentType(incomingHeaders.getContentType());
        }
        String acceptHeader = incomingHeaders.getFirst("Accept");
        if (acceptHeader != null) {
            headers.set("Accept", acceptHeader);
        }

        HttpEntity<byte[]> request = new HttpEntity<>(body, headers);

        log.debug("Forwarding {} {} -> {} (body: {} bytes)", method, path, targetUrl,
                body == null ? 0 : body.length);

        try {
            return restTemplate.exchange(
                    URI.create(targetUrl),
                    HttpMethod.valueOf(method),
                    request,
                    byte[].class);
        } catch (HttpStatusCodeException e) {
            return ResponseEntity.status(e.getStatusCode())
                    .headers(e.getResponseHeaders())
                    .body(e.getResponseBodyAsByteArray());
        } catch (ResourceAccessException e) {
            log.warn("Network error forwarding to {}: {}", instance.getInstanceId(), e.getMessage());
            throw e;
        }
    }
}
