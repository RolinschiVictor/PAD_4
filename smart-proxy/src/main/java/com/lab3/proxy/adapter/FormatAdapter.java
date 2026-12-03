package com.lab3.proxy.adapter;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.dataformat.xml.XmlMapper;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

@Slf4j
@Component
public class FormatAdapter {

    private final ObjectMapper jsonMapper = new ObjectMapper();
    private final XmlMapper xmlMapper = new XmlMapper();

    /** Convertește JSON → XML. */
    public byte[] jsonToXml(byte[] json) {
        if (json == null || json.length == 0) return json;
        try {
            JsonNode node = jsonMapper.readTree(json);
            if (node.isArray()) {
                var items = jsonMapper.createObjectNode();
                items.set("item", node);
                return xmlMapper.writer().withRootName("items").writeValueAsBytes(items);
            }
            return xmlMapper.writeValueAsBytes(node);
        } catch (Exception e) {
            log.warn("JSON→XML conversion failed: {}", e.getMessage());
            return json;  // fallback: returnează originalul
        }
    }

    /** Convertește XML → JSON. */
    public byte[] xmlToJson(byte[] xml) {
        if (xml == null || xml.length == 0) return xml;
        try {
            JsonNode node = xmlMapper.readTree(xml);
            return jsonMapper.writeValueAsBytes(node);
        } catch (Exception e) {
            log.warn("XML→JSON conversion failed: {}", e.getMessage());
            return xml;  // fallback
        }
    }

    /** Detectează dacă un body e JSON (începe cu `{` sau `[`). */
    public boolean isJson(byte[] body) {
        if (body == null || body.length == 0) return false;
        for (byte b : body) {
            if (b == ' ' || b == '\n' || b == '\r' || b == '\t') continue;
            return b == '{' || b == '[';
        }
        return false;
    }

    /** Detectează dacă un body e XML (începe cu `<`). */
    public boolean isXml(byte[] body) {
        if (body == null || body.length == 0) return false;
        for (byte b : body) {
            if (b == ' ' || b == '\n' || b == '\r' || b == '\t') continue;
            return b == '<';
        }
        return false;
    }
}
