"""HTTP/network boundary spy for broker mutation endpoints.

The spy records outbound mutation attempts. The disabled adapter must refuse
locally so this spy observes zero mutation requests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

KITE_API_HOST = "api.kite.trade"
MUTATION_METHODS = frozenset({"POST", "PUT", "DELETE"})


def is_mutation_request(method: str, url: str) -> bool:
    verb = str(method or "").upper()
    parsed = urlparse(str(url or ""))
    path = parsed.path or str(url or "")
    host = (parsed.hostname or "").lower()
    mutation_path = "/orders" in path or path.rstrip("/").endswith("/orders")
    kite_host = (not host) or host == KITE_API_HOST or host.endswith(".kite.trade")
    return verb in MUTATION_METHODS and mutation_path and kite_host


@dataclass
class MutationNetworkSpy:
    outbound: list[dict[str, Any]] = field(default_factory=list)
    blocked_local: list[dict[str, Any]] = field(default_factory=list)

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        record = {"method": str(method).upper(), "url": str(url), "kwargs_keys": sorted(kwargs)}
        if is_mutation_request(method, url):
            self.outbound.append(record)
        raise RuntimeError("network_transport_must_not_be_used_while_execution_disabled")

    def record_local_refusal(self, action: str, detail: str) -> None:
        self.blocked_local.append({"action": action, "detail": detail})

    @property
    def mutation_request_count(self) -> int:
        return len(self.outbound)

    def assert_no_mutation_transmitted(self) -> None:
        if self.outbound:
            raise AssertionError(f"mutation_network_requests_transmitted:{self.outbound}")
