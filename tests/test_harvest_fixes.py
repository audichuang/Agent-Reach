"""Failures seen in real agent transcripts, 2026-12."""

import pytest

from agent_reach.backends import opencli
from agent_reach.channels import twitter
from agent_reach.channels.firecrawl import FirecrawlChannel
from agent_reach.channels.reddit import RedditChannel
from agent_reach.channels.twitter import TwitterChannel
from agent_reach.channels.web import WebChannel
from agent_reach.runtime import browser, public_web, state
from agent_reach.runtime.dispatch import find_action, run_action
from agent_reach.runtime.result import (
    NOT_FOUND,
    RATE_LIMITED,
    UPSTREAM_BROKEN,
    ReachError,
    make_item,
)


def _x_answer(posts, **receipt):
    return {"ok": True, "data": {"posts": posts, "receipt": receipt}}


def test_x_search_keeps_posts_from_a_partly_unreadable_timeline(monkeypatch):
    seen = []
    post = {"url": "https://x.com/i/status/1", "text": "hi", "created_at": "Wed Dec 23 19:36:09 +0000 2026"}
    monkeypatch.setattr(twitter, "opencli_call",
                        lambda site, args, **kw: seen.append(args) or _x_answer([post], stop_reason="upstream_partial"))
    items = TwitterChannel()._opencli_search(query="q", limit=5, timeout=5)
    assert "--coverage" in seen[0]
    assert items[0]["raw"]["search_incomplete"] == "upstream_partial"
    assert items[0]["text"] == "hi" and items[0]["published_at"] == "2026-12-23T19:36:09Z"


def test_x_search_without_posts_is_no_result_not_an_outage(monkeypatch):
    monkeypatch.setattr(twitter, "opencli_call", lambda *a, **kw: _x_answer([]))
    with pytest.raises(ReachError) as err:
        TwitterChannel()._opencli_search(query="q", limit=5, timeout=5)
    assert err.value.code == NOT_FOUND and "different words" in err.value.hint


@pytest.mark.parametrize("value", ["2026-12-01T00:00:00Z", "3小时前", None])
def test_other_date_shapes_pass_through(value):
    assert opencli._iso_date(value) == value


def test_an_empty_firecrawl_page_does_not_pause_other_urls(monkeypatch):
    pages = iter([{"markdown": ""}, {"markdown": "Body"}])
    monkeypatch.setattr(FirecrawlChannel, "_call", lambda *a, **kw: next(pages))
    assert not run_action(FirecrawlChannel(), "scrape", {"target": "https://a.test/guess"})["ok"]
    assert run_action(FirecrawlChannel(), "scrape", {"target": "https://a.test/real"})["ok"]


def test_scoped_search_tries_keenable_when_exa_leaves_the_site(monkeypatch):
    hit = make_item(title="Post", url="https://www.reddit.com/r/python/comments/1/x", text="t")
    monkeypatch.setattr(WebChannel, "_exa_search", lambda self, **kw: [make_item(url="https://blog.test/", text="t")])
    monkeypatch.setattr(WebChannel, "_keenable_search", lambda self, **kw: [hit])
    ch = RedditChannel()
    out = public_web.attempt(ch, find_action(ch, "search"), {"query": "q", "limit": 3}, timeout=10)
    assert out["ok"] and out["items"][0]["url"] == hit["url"]
    assert [a["backend"] for a in out["meta"]["attempts"]] == [
        "public-web/exa", "public-web/content-check", "public-web/keenable"]


def test_a_paused_keenable_is_not_called_after_exa_leaves_the_site(monkeypatch):
    calls = []

    def limited(self, **kw):
        calls.append(kw)
        raise ReachError(RATE_LIMITED, "429")

    monkeypatch.setattr(WebChannel, "_exa_search", lambda self, **kw: [make_item(url="https://blog.test/", text="t")])
    monkeypatch.setattr(WebChannel, "_keenable_search", limited)
    ch = RedditChannel()
    for _ in range(2):
        out = public_web.attempt(ch, find_action(ch, "search"), {"query": "q", "limit": 3}, timeout=10)
    assert len(calls) == 1 and out["error"]["code"] == UPSTREAM_BROKEN


def test_chrome_fallback_is_named_when_a_site_refuses(monkeypatch):
    message = "TypeError: Failed to fetch"

    def refuse(*_a, **_kw):
        raise ReachError(UPSTREAM_BROKEN, message, hint="upstream hint")

    monkeypatch.setattr("agent_reach.runtime.browser_binding.environment", lambda site: {})
    monkeypatch.setattr(opencli, "_run_opencli", refuse)
    for reason, named in (("download failed", True), ("", False)):
        monkeypatch.setattr(browser, "fallback_reason", lambda reason=reason: reason)
        with pytest.raises(ReachError) as err:
            opencli.opencli_call("twitter", ["search", "q"], timeout=5)
        assert ("--retry-cloak" in err.value.hint) is named
    monkeypatch.setattr(browser, "fallback_reason", lambda: "download failed")
    message = "HTTP 404: user not found"
    with pytest.raises(ReachError) as err:
        opencli.opencli_call("twitter", ["profile", "q"], timeout=5)
    assert err.value.hint == "upstream hint"


def test_reddit_block_hint_names_reach_commands_only(monkeypatch):
    def blocked(*_a, **_kw):
        raise ReachError(UPSTREAM_BROKEN, 'Reddit blocked /r/x with its "blocked by network security" page (HTTP 403).',
                         hint="if `opencli reddit whoami` works, wait")

    monkeypatch.setattr("agent_reach.channels.reddit.opencli_call", blocked)
    out = run_action(RedditChannel(), "subreddit", {"name": "x"})
    assert "opencli" not in out["error"]["hint"] and "firecrawl scrape" in out["error"]["hint"]
    assert state.load()["backend_health"]["reddit"]["subreddit"]["opencli"]["code"] == UPSTREAM_BROKEN
