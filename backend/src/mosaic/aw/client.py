"""Thin wrapper over aw-client's ActivityWatchClient.

One object that can point at either the live store (5600) or the testing store
(5666), exposing just what Mosaic needs: bucket listing, event read/write,
bucket creation, and AQL queries.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import requests
from aw_client import ActivityWatchClient
from aw_client.client import always_raise_for_request_errors
from aw_core.models import Event

# aw_client issues module-level requests.* calls with NO timeout, so a stalled
# aw-server would hang the API/coach forever. Cap every call from our wrapper.
_TIMEOUT = 15.0


def _split(url: str) -> tuple[str, int]:
    p = urlparse(url)
    return p.hostname or "127.0.0.1", p.port or 5600


def _patch_timeouts(client: ActivityWatchClient) -> None:
    """Rebind the client's low-level _get/_post/_delete with a default timeout.

    Mirrors aw_client.client's originals (same headers/encoding + the
    raise-for-status decorator), only adding ``timeout=_TIMEOUT``.
    """

    @always_raise_for_request_errors
    def _get(endpoint: str, params: dict | None = None) -> requests.Response:
        return requests.get(client._url(endpoint), params=params, timeout=_TIMEOUT)

    @always_raise_for_request_errors
    def _post(endpoint: str, data: Any, params: dict | None = None) -> requests.Response:
        headers = {"Content-type": "application/json", "charset": "utf-8"}
        return requests.post(
            client._url(endpoint),
            data=bytes(json.dumps(data), "utf8"),
            headers=headers,
            params=params,
            timeout=_TIMEOUT,
        )

    @always_raise_for_request_errors
    def _delete(endpoint: str, data: Any = None) -> requests.Response:
        headers = {"Content-type": "application/json"}
        return requests.delete(
            client._url(endpoint),
            data=json.dumps(data if data is not None else {}),
            headers=headers,
            timeout=_TIMEOUT,
        )

    client._get, client._post, client._delete = _get, _post, _delete


class AW:
    def __init__(self, url: str = "http://127.0.0.1:5600", name: str = "mosaic") -> None:
        host, port = _split(url)
        self.url = url
        # testing=False so it honors the explicit host/port we pass.
        self.client = ActivityWatchClient(name, host=host, port=port, testing=False)
        _patch_timeouts(self.client)

    def close(self) -> None:
        """Release the fcntl SingleInstance lock held by this client."""
        try:
            fp = self.client.instance.fp
            fp.close()
        except Exception:
            pass

    def __enter__(self) -> "AW":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # -- reads ---------------------------------------------------------------
    def buckets(self) -> dict:
        return self.client.get_buckets()

    def get_events(
        self,
        bucket_id: str,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = -1,
    ) -> list[Event]:
        return self.client.get_events(bucket_id, start=start, end=end, limit=limit)

    def query(self, statements: list[str], start: datetime, end: datetime) -> list:
        """Run an AQL query over a single [start, end) period; returns the result list."""
        query_str = "\n".join(statements)
        results = self.client.query(query_str, [(start, end)])
        return results[0] if results else []

    # -- writes --------------------------------------------------------------
    def create_bucket(self, bucket_id: str, event_type: str) -> None:
        try:
            self.client.create_bucket(bucket_id, event_type=event_type, queued=False)
        except Exception:  # noqa: BLE001 - already exists (304) or transient; ignore
            pass

    def insert_event(self, bucket_id: str, event: Event) -> None:
        self.client.insert_event(bucket_id, event)
