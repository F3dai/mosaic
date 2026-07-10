"""Thin wrapper over aw-client's ActivityWatchClient.

One object that can point at either the live store (5600) or the testing store
(5666), exposing just what Mosaic needs: bucket listing, event read/write,
bucket creation, and AQL queries.
"""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlparse

from aw_client import ActivityWatchClient
from aw_core.models import Event


def _split(url: str) -> tuple[str, int]:
    p = urlparse(url)
    return p.hostname or "127.0.0.1", p.port or 5600


class AW:
    def __init__(self, url: str = "http://127.0.0.1:5600", name: str = "mosaic") -> None:
        host, port = _split(url)
        self.url = url
        # testing=False so it honors the explicit host/port we pass.
        self.client = ActivityWatchClient(name, host=host, port=port, testing=False)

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
