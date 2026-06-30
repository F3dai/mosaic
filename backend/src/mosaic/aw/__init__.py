"""ActivityWatch access layer: thin client wrapper, bucket resolution, AQL builders."""

from .client import AW
from .buckets import afk_bucket, web_bucket, window_bucket

__all__ = ["AW", "window_bucket", "afk_bucket", "web_bucket"]
