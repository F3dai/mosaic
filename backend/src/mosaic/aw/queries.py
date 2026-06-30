"""AQL (ActivityWatch Query Language) builders.

Each returns a list of statement strings to pass to AW.query(); the final RETURN
is the result. We AFK-filter everything so idle time never inflates the numbers.

NOTE: aw-server-rust's parser requires DOUBLE-quoted string literals (single quotes
raise a ParsingError), so all literals below use double quotes.
"""

from __future__ import annotations


def _afk_filtered(source_var: str, source_bucket: str, afk_bucket: str) -> list[str]:
    return [
        f'{source_var} = flood(query_bucket("{source_bucket}"));',
        f'afk = flood(query_bucket("{afk_bucket}"));',
        'afk = filter_keyvals(afk, "status", ["not-afk"]);',
        f"{source_var} = filter_period_intersect({source_var}, afk);",
    ]


def breakdown_by_app(window_bucket: str, afk_bucket: str) -> list[str]:
    """Active time merged per application, sorted by duration desc."""
    return _afk_filtered("window", window_bucket, afk_bucket) + [
        'merged = merge_events_by_keys(window, ["app"]);',
        "RETURN = sort_by_duration(merged);",
    ]


def timeline(window_bucket: str, afk_bucket: str) -> list[str]:
    """AFK-filtered window events in chronological order (the raw blocks for the ribbon)."""
    return _afk_filtered("window", window_bucket, afk_bucket) + [
        "RETURN = sort_by_timestamp(window);",
    ]


def web_active(web_bucket: str, afk_bucket: str) -> list[str]:
    """AFK-filtered browser-tab events (rolled up to domains in Python)."""
    return _afk_filtered("web", web_bucket, afk_bucket) + [
        "RETURN = sort_by_duration(web);",
    ]
