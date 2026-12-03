"""Lab 3 HTTP contract. The server and the README inventory share this catalog."""

from dataclasses import dataclass
from itertools import chain

TEXT = {"type": "string", "minLength": 1}
SEGMENT = {**TEXT, "pattern": r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*$"}
URL = {**TEXT, "format": "uri"}
DATE = {**TEXT, "format": "date-time"}
NONNEGATIVE = {"type": "integer", "minimum": 0, "maximum": 2147483647}
DELAY = {"type": "integer", "minimum": 0, "maximum": 3000}


@dataclass(frozen=True)
class Route:
    name: str
    service: str
    method: str
    path: str
    path_params: tuple = ()
    query: tuple = ()
    body: tuple = ()
    optional: tuple = ()
    approved_url: str | None = None

    @property
    def schema(self):
        fields = dict(chain(self.path_params, self.query, self.body))
        required = [field for field in fields if field not in self.optional]
        if self.service == "proxy" and self.path.startswith("/api/"):
            fields["priority"] = {"enum": ["HIGH", "NORMAL", "LOW"]}
        if self.path.startswith("/api/") and self.method in {"GET", "POST", "PUT"}:
            fields["format"] = {"enum": ["json", "xml"]}
        result = {"type": "object", "properties": fields, "additionalProperties": False}
        if required:
            result["required"] = required
        return result


ID = (("id", SEGMENT),)
BACKEND = (("backendId", SEGMENT),)
SERVICE = (("serviceName", SEGMENT),)
INSTANCE = (*SERVICE, ("instanceId", SEGMENT))
WEBHOOK = (("webhookUrl", URL),)
SINCE = (("since", DATE),)
PAGE = (("page", NONNEGATIVE), ("size", {**NONNEGATIVE, "minimum": 1}))


def content_routes(service):
    def endpoint(name, method, path, **parameters):
        return Route(f"{service}_{name}", service, method, "/api/" + path, **parameters)

    write_routing = {"query": (("userId", TEXT),), "optional": ("userId",)} if service == "proxy" else {}
    return [
        endpoint("create_post", "POST", "posts", body=(("userId", TEXT), ("text", TEXT))),
        endpoint("list_posts", "GET", "posts", query=(("userId", TEXT), *PAGE), optional=("userId", "page", "size")),
        endpoint("get_post", "GET", "posts/{id}", path_params=ID),
        endpoint("update_post", "PUT", "posts/{id}", path_params=ID, body=(("text", TEXT),), **write_routing),
        endpoint("like_post", "PATCH", "posts/{id}/like", path_params=ID, **write_routing),
        endpoint("delete_post", "DELETE", "posts/{id}", path_params=ID, **write_routing),
        endpoint("create_user", "POST", "users", body=(("username", TEXT), ("email", {**TEXT, "format": "email"}))),
        endpoint("list_users", "GET", "users"),
        endpoint("get_user", "GET", "users/{id}", path_params=ID),
    ]


def actuator_routes(service, full=True):
    def endpoint(name, suffix="", **parameters):
        return Route(f"{service}_actuator_{name}", service, "GET", "/actuator" + suffix, **parameters)

    common = [
        endpoint("links"),
        endpoint("health", "/health"),
        endpoint("health_component", "/health/{path}",
                 path_params=(("path", {**TEXT, "pattern": r"^[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*$"}),)),
    ]
    if not full:
        return common
    return [
        *common,
        endpoint("info", "/info"),
        endpoint("metrics", "/metrics"),
        endpoint("metric", "/metrics/{requiredMetricName}", path_params=(("requiredMetricName", SEGMENT),),
                 query=(("tag", {"type": "array", "items": {**TEXT, "pattern": r"^[^:]+:.+$"}}),),
                 optional=("tag",)),
    ]


ROUTES = [
    *content_routes("proxy"),
    Route("proxy_health", "proxy", "GET", "/health"),
    Route("proxy_metrics", "proxy", "GET", "/metrics"),
    Route("proxy_reset_metrics", "proxy", "POST", "/metrics/reset"),
    Route("proxy_cache_stats", "proxy", "GET", "/cache/stats"),
    Route("proxy_flush_cache", "proxy", "DELETE", "/cache/flush"),
    Route("proxy_circuits", "proxy", "GET", "/circuit/status"),
    Route("proxy_priority", "proxy", "GET", "/priority/status"),
    Route("proxy_limits", "proxy", "GET", "/limits/status"),
    Route("proxy_backends", "proxy", "GET", "/admin/backends"),
    Route("proxy_open_circuit", "proxy", "POST", "/admin/circuit/{backendId}/open", path_params=BACKEND),
    Route("proxy_close_circuit", "proxy", "POST", "/admin/circuit/{backendId}/close", path_params=BACKEND),
    Route("proxy_refresh_backends", "proxy", "POST", "/admin/refresh"),
    Route("proxy_set_backend_delay", "proxy", "POST", "/admin/slow/{backendId}",
          path_params=BACKEND, query=(("delayMs", DELAY),), optional=("delayMs",)),
    Route("proxy_reset_backend", "proxy", "POST", "/admin/reset/{backendId}", path_params=BACKEND),
    *actuator_routes("proxy"),
    *content_routes("dw"),
    Route("dw_health", "dw", "GET", "/health"),
    Route("dw_ready", "dw", "GET", "/ready"),
    Route("dw_sync_updates", "dw", "GET", "/sync/updates", query=SINCE, optional=("since",)),
    Route("dw_sync_entity_updates", "dw", "GET", "/sync/updates/{entityType}",
          path_params=(("entityType", SEGMENT),), query=SINCE, optional=("since",)),
    Route("dw_sync_subscribe", "dw", "POST", "/sync/subscribe", body=WEBHOOK, approved_url="webhookUrl"),
    Route("dw_sync_unsubscribe", "dw", "DELETE", "/sync/subscribe", body=WEBHOOK),
    Route("dw_sync_subscriber_count", "dw", "GET", "/sync/subscribers/count"),
    Route("dw_chaos_status", "dw", "GET", "/chaos/status"),
    Route("dw_chaos_set_delay", "dw", "POST", "/chaos/slow", query=(("delayMs", DELAY),)),
    Route("dw_chaos_reset", "dw", "POST", "/chaos/reset"),
    *actuator_routes("dw"),
    Route("discovery_health", "discovery", "GET", "/health"),
    Route("discovery_register", "discovery", "POST", "/registry/register", body=(
        *INSTANCE, ("url", URL), ("blocId", {"enum": ["1", "2", "3"]}),
        ("role", {"enum": ["primary", "secondary"]}),
    ), optional=("blocId", "role"), approved_url="url"),
    Route("discovery_heartbeat", "discovery", "POST", "/registry/heartbeat/{serviceName}/{instanceId}",
          path_params=INSTANCE),
    Route("discovery_deregister", "discovery", "DELETE", "/registry/{serviceName}/{instanceId}",
          path_params=INSTANCE),
    Route("discovery_healthy_instances", "discovery", "GET", "/registry/services/{serviceName}", path_params=SERVICE),
    Route("discovery_all_instances", "discovery", "GET", "/registry/services/{serviceName}/all", path_params=SERVICE),
    *actuator_routes("discovery"),
    *actuator_routes("sync", full=False),
]
