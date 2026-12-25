"""Keenable backend of the web channel: key rotation, failover and independence from Exa."""

import io
import json
import urllib.error

import pytest

from agent_reach.channels import web
from agent_reach.channels.web import WebChannel
from agent_reach.config import Config
from agent_reach.runtime import state
from agent_reach.runtime.dispatch import run_action
from agent_reach.runtime.result import NOT_FOUND, RATE_LIMITED, UPSTREAM_BROKEN, ReachError

URL = "https://example.com/a"
PAGE = {"results": [{"url": URL, "title": "T", "content": "Body", "truncated": False, "total_chars": 4}]}


def _http_error(status, code):
    body = json.dumps({"code": code, "message": code}).encode()
    return urllib.error.HTTPError("https://api.keenable.ai", status, code, {}, io.BytesIO(body))


@pytest.fixture
def api(monkeypatch):
    """Scripted Keenable: answers[key] is a payload or an exception; records the keys used."""
    answers, used = {}, []

    def request(url, *, headers, **_kwargs):
        key = headers.get("X-API-Key")
        assert url.endswith("/public") == (key is None)
        used.append(key)
        answer = answers.get(key, PAGE)
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer).encode()

    monkeypatch.setattr(web, "http_request", request)
    return answers, used


def _read(**kwargs):
    return run_action(WebChannel(), "read", {"target": URL}, **kwargs)


def test_calls_spread_over_all_keys(api):
    Config().set("keenable_api_keys", "k1, k2\nk3")
    for _ in range(60):
        assert _read()["backend"] == "keenable"
    assert set(api[1]) == {"k1", "k2", "k3"} and len(api[1]) == 60


def test_without_keys_the_keyless_endpoint_is_used(api):
    assert _read()["backend"] == "keenable"
    assert api[1] == [None]


@pytest.mark.parametrize("status,code", [(401, "invalid_api_key"), (402, "insufficient_credits"),
                                         (429, "rate_limit_per_second")])
def test_a_spent_key_falls_over_to_the_next(api, monkeypatch, status, code):
    monkeypatch.setattr(web.random, "shuffle", lambda keys: None)
    Config().set("keenable_api_keys", "spent,good")
    api[0]["spent"] = _http_error(status, code)
    assert _read()["backend"] == "keenable"
    assert api[1] == ["spent", "good"]


@pytest.mark.parametrize("answer", [
    {"results": [{"url": URL, "error": {"status": 404, "code": "page_not_found", "message": "gone"}}]},
    _http_error(403, "target_blocked"),
    _http_error(429, "target_rate_limited"),
])
def test_an_unreadable_page_tries_jina_once_and_does_not_pause_keenable(api, monkeypatch, answer):
    Config().set("keenable_api_keys", "k1,k2")
    api[0].update(k1=answer, k2=answer)
    monkeypatch.setattr(WebChannel, "read", lambda self, url, timeout: "Title: J\nMarkdown Content:\njina body")
    out = _read()
    assert out["backend"] == "jina" and len(api[1]) == 1
    assert not state.load().get("backend_health", {}).get("web", {}).get("read")


def test_exa_rate_limit_falls_back_to_keenable_and_pauses_only_exa(api, monkeypatch):
    calls = []

    def limited(self, **_kwargs):
        calls.append(1)
        raise ReachError(RATE_LIMITED, "Exa: 429")

    monkeypatch.setattr(WebChannel, "_exa_search", limited)
    api[0][None] = {"results": [{"title": "Hit", "url": URL, "snippet": "s", "content": "Body", "published_at": "2026-01-01T00:00:00Z"}]}
    for _ in range(2):
        out = run_action(WebChannel(), "search", {"query": "q"})
        assert out["backend"] == "keenable" and out["items"][0]["text"] == "s"
    assert len(calls) == 1
    assert not state.load().get("cooldowns")
    assert _read()["ok"]


def test_every_allowance_spent_reports_rate_limited(api, monkeypatch):
    Config().set("keenable_api_keys", "k1,k2")
    for key in ("k1", "k2"):
        api[0][key] = _http_error(402, "insufficient_credits")
    out = run_action(WebChannel(), "search", {"query": "q"}, only_backend="keenable")
    assert out["error"]["code"] == RATE_LIMITED and sorted(api[1]) == ["k1", "k2"]


def test_unrecognized_payload_is_not_an_empty_success(api):
    api[0][None] = {"status": "maintenance"}
    out = run_action(WebChannel(), "search", {"query": "q"}, only_backend="keenable")
    assert out["error"]["code"] == UPSTREAM_BROKEN


def test_new_keys_lift_the_pause_left_by_spent_ones(api, monkeypatch):
    monkeypatch.setattr(WebChannel, "read", lambda self, url, timeout: "Title: J\nMarkdown Content:\njina body")
    Config().set("keenable_api_keys", "spent")
    api[0]["spent"] = _http_error(402, "insufficient_credits")
    assert _read()["backend"] == "jina"
    assert _read()["backend"] == "jina" and api[1] == ["spent"]
    Config().set("keenable_api_keys", "fresh")
    assert _read()["backend"] == "keenable"


def test_keenable_limit_does_not_hide_a_missing_page(api, monkeypatch):
    def missing(self, **_kwargs):
        raise ReachError(NOT_FOUND, "the page answered HTTP 404")

    api[0][None] = _http_error(429, "public_rate_limit_hourly")
    monkeypatch.setattr(WebChannel, "_jina_read", missing)
    assert _read()["error"]["code"] == NOT_FOUND


def test_check_still_tests_keenable_when_exa_is_limited(api, monkeypatch):
    from agent_reach.runtime import manage

    def limited(self, **_kwargs):
        raise ReachError(RATE_LIMITED, "Exa: 429")

    monkeypatch.setattr(WebChannel, "_exa_search", limited)
    out = manage.run_checks(["web"])
    assert ("search", "keenable") in {(r["action"], r["backend"]) for r in out["results"]}
