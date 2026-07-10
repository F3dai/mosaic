from datetime import date

from mosaic.coaching.redaction import Denylist, scrub
from mosaic.coaching.schemas import AppStat, DayContext, DomainStat, TimelineBlock


def _ctx():
    return DayContext(
        date=date(2026, 6, 30),
        total_active_minutes=70,
        apps=[AppStat(app="KeePassXC", minutes=10), AppStat(app="Code", minutes=60, title_samples=["a.py"])],
        timeline=[
            TimelineBlock(start="2026-06-30T09:00:00", end="2026-06-30T09:10:00", app="KeePassXC", title="vault", minutes=10),
            TimelineBlock(start="2026-06-30T09:10:00", end="2026-06-30T10:00:00", app="Code", title="reset password form", minutes=50),
        ],
        domains=[DomainStat(domain="mail.google.com", minutes=5), DomainStat(domain="github.com", minutes=20)],
    )


def test_drop_action_removes_denied_app_and_domain():
    dl = Denylist(default_action="drop", apps=["keepassxc"], url_domains=["mail.google.com"], title_regex=["(?i)password"])
    out, audit = scrub(_ctx(), dl)
    assert all(a.app != "KeePassXC" for a in out.apps)
    assert all("mail.google.com" not in d.domain for d in out.domains)
    # the "reset password form" title is dropped to [redacted] but its block stays
    code_blocks = [b for b in out.timeline if b.app == "Code"]
    assert code_blocks and code_blocks[0].title == "[redacted]"
    assert audit.dropped >= 2


def test_title_samples_withheld_by_default():
    out, _ = scrub(_ctx(), Denylist())
    code = [a for a in out.apps if a.app == "Code"][0]
    assert code.title_samples == []  # send_title_samples defaults to False


def test_disabled_denylist_is_a_noop():
    # Master toggle off: nothing is filtered even with matching rules present.
    dl = Denylist(enabled=False, default_action="drop", apps=["keepassxc"],
                  url_domains=["mail.google.com"], title_regex=["(?i)password"])
    ctx = _ctx()
    out, audit = scrub(ctx, dl)
    assert out is ctx  # unchanged context returned as-is
    assert [a.app for a in out.apps] == ["KeePassXC", "Code"]
    assert [d.domain for d in out.domains] == ["mail.google.com", "github.com"]
    assert audit.dropped == 0 and audit.masked == 0
