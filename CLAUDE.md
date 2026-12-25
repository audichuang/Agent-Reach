# CLAUDE.md

## Project
Agent Reach — one read-only CLI (`agent-reach <channel> <action>`) that gives AI agents search/read access to internet platforms, returning one JSON envelope per call.
Private downstream of github.com/Panniantong/Agent-Reach | License: MIT | Version: 1.6.1.1

## Commands
- `uv venv && uv pip install -c constraints.txt -e '.[dev]'` — Dev install with pytest, ruff, mypy (keep it out of the user's real `~/.agent-reach`)
- `pytest tests/ -v` — All tests
- Live-test a channel that shells out (e.g. firecrawl) by calling its backend method under the real HOME; the CLI writes `~/.agent-reach/state.json` and has no state-dir override, while a fake HOME breaks npx-launched MCP servers
- `python scripts/render_skill.py` — Re-render `.aghub/agent-reach/` after touching `agent_reach/skill/` or any channel

## Structure
- `agent_reach/cli.py` — entry point only; commands live in `agent_reach/runtime/cli.py`
- `agent_reach/runtime/` — dispatch, management (`manage.py`: add/setup/update/skill), dedicated browser, state
- `agent_reach/channels/` — one file per platform, subclass of `channels/base.py` `Channel`, registered in `channels/__init__.py`
- `agent_reach/backends/` — shared upstream adapters (OpenCLI, CloakBrowser)
- `agent_reach/skill/` — SKILL.md template + references, rendered by `manage.render_skill()`. Agents using the skill almost never open references (macmini 2026-11: 0 reads in 42 loads), so any rule they must follow during normal use belongs in SKILL.md; references hold details
- `.aghub/agent-reach/` — rendered copy that aghub syncs (generated; never edit by hand). Keep it under a path that sorts before `agent_reach/`: aghub dedups same-name skills first-seen, so anywhere later loses to the raw template

## Downstream changes (keep through upstream syncs)
- `channels/firecrawl.py` — Firecrawl MCP via mcporter, config `~/.agent-reach/firecrawl.json`
- `channels/web.py` Keenable backend — first for `web read`, after Exa for `web search`; keys in `keenable_api_keys` (`configure keenable-keys --stdin`, comma separated; sources are 1Password `Agent` items `Keenable API Key <n>`), each call picks one at random and moves on when a key is spent; no keys = keyless endpoint
- `channels/twitter.py` search passes `--coverage`: without it OpenCLI drops every post when X adds one timeline entry it cannot parse
- `Channel.independent_backends` — `web` only: a provider's rate limit pauses that backend, not the channel
- `manage.DOWNSTREAM_SOURCE` — `update` reinstalls `audichuang/Agent-Reach@local`, never the public release; an explicit `update` reinstalls it even when the version is unchanged (`reinstalled`, `reason` in the result), because fixes land on `local` without a bump
- `manage._externally_managed` — an aghub symlink at `~/.agents/skills/agent-reach` is left alone
- `backends/opencli._opencli_error` — OpenCLI "HTML instead of JSON" maps to UPSTREAM_BROKEN, not NEED_LOGIN, so added channels reach the public-web fallback
- `channels/google_news.py`, `channels/hackernews.py` — no-browser news channels over OpenCLI (`google news`, `hackernews`); default level, tools `opencli`+`node`, no login
- `backends/opencli.py` `opencli_public_items` — backend label `opencli-public` skips the browser binding, query slot and pacing in dispatch; use it for any OpenCLI site that needs no browser
- `runtime/session_reuse.prepare(self_heal=True)` / `login --self-heal` — agent-run re-import that refuses (NEED_LOGIN) when the record is `blocked` or `manual`; `--import-existing` stays upstream-forced
- Skill: narrowed description, dedicated skills (redbook) first, `references/downstream.md`, `references/firecrawl.md` and `references/research.md` (news URL lookup, subagent preflight)

## Release and rollout
- PRs into `local` are merged by the agent (merge commit) once review and CI pass
- After merging into `local`: `agent-reach update` on ubuntu, macmini and MacBook Pro (local install since 2026-11-22, no longer an SSH shim to ubuntu), then `aghub-cli -g source sync audichuang/Agent-Reach --skill agent-reach --update --yes` on all three
- Then on each host run `agent-reach twitter search` and `reddit search`, and check that `agent-reach browser status` says `backend: cloakbrowser`: a failed CloakBrowser download leaves the host on system Chrome, which X and Reddit refuse, while `web read` keeps working (MacBook Pro ran like that unnoticed 2026-11-22..12-25; fix: `agent-reach browser setup --retry-cloak`). ubuntu has no X login, so NEED_LOGIN there is expected
- Release: on a release branch run `python scripts/record_release_acceptance.py` on ubuntu, then from a clone of the same commit on macmini with `--only <channels that failed>` (macmini has the X login ubuntu lacks; rows are kept per source digest) and copy `.github/release-acceptance.json` back. Actions nobody can test go into `waived` by hand with a reason; tag `v<version>` on the merge commit in `local`
- After changing skill text, rerun with skillgenie the `tests/skill_evals/research-depth/` cases that exercise the edited sections plus one nearby case the old version already passes (previous snapshot vs new, sonnet), not the whole set: `tests/skill_evals/run_live.py --ids …` runs and grades both arms. Run them together: ~40 live runs trip Exa's rate limit (about 1 h) and `web search` then answers from Keenable instead. Rules an edit must not break are in `evals/agent-reach/must_keep.json` (skillgenie `must_keep.py … --evals-dir evals/agent-reach`; its lint looks only there). Record results in `tests/skill_evals/<topic>-<date>.json`

## Rules
- NEVER modify upstream open source projects' source code; channels only route and call public APIs/CLIs
- Version in `pyproject.toml` and `agent_reach/__init__.py` must match
- Downstream releases use a fourth number on top of the upstream version (`1.6.1.1`, tag `v1.6.1.1`); `update_notice.version_tuple` only parses all-numeric parts, so no `.post`/`+local`. On upstream sync take upstream's version and CHANGELOG head
- Use a new branch for changes and target PRs to `local`, this private downstream's deployment branch. Keep `main` for upstream history.
- Upstream sync: fast-forward `main` to `upstream/main`, then merge `main` into a branch off `local`; on conflicts in `.github/release-acceptance.json` take upstream's copy (CI does not check it; the next downstream release re-records our rows)
- Before committing: `pytest -q` green and `ruff check` clean (the lint the user works with). The CI pytest workflow (upstream's) also runs `mypy agent_reach`, so run it before opening a PR
- Commit format: `type(scope): message` (one commit = one thing)
