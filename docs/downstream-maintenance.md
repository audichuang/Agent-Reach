# Downstream maintenance

## Changes to keep through upstream syncs

- `channels/firecrawl.py` — Firecrawl MCP via mcporter, config `~/.agent-reach/firecrawl.json`
- `channels/web.py` Keenable backend — first for `web read`, after Exa for `web search`; keys in `keenable_api_keys` (`configure keenable-keys --stdin`, comma separated; sources are 1Password `Agent` items `Keenable API Key <n>`), each call picks one at random and moves on when a key is spent; no keys = keyless endpoint
- `channels/twitter.py` search passes `--coverage`: without it OpenCLI drops every post when X adds one timeline entry it cannot parse
- `Channel.independent_backends` — `web` only: a provider's rate limit pauses that backend, not the channel
- `manage.DOWNSTREAM_SOURCE` — `update` reinstalls `audichuang/Agent-Reach@local`, never the public release, and does so even when the version is unchanged, because fixes land on `local` without a bump
- `manage._externally_managed` — an aghub symlink at `~/.agents/skills/agent-reach` is left alone
- `backends/opencli._opencli_error` — OpenCLI "HTML instead of JSON" maps to UPSTREAM_BROKEN, not NEED_LOGIN, so added channels reach the public-web fallback
- `channels/google_news.py`, `channels/hackernews.py` — no-browser news channels over OpenCLI
- `backends/opencli.py` `opencli_public_items` — backend label `opencli-public` skips the browser binding, query slot and pacing in dispatch; use it for any OpenCLI site that needs no browser
- `runtime/session_reuse.prepare(self_heal=True)` / `login --self-heal` — agent-run re-import that refuses (NEED_LOGIN) when the record is `blocked` or `manual`; `--import-existing` stays upstream-forced
- `browser_watcher._no_clone_args`, `browser.chrome_argv` — on macOS disable `MacAppCodeSignClone`, else each launch creates a `code_sign_clone` in `/var/folders` and leftovers pile up; Chromium obeys only the last `--disable-features`, so the Cloak one repeats the list read from the installed Playwright
- Skill: narrowed description, dedicated skills (redbook) first, `references/downstream.md`, `references/firecrawl.md`, `references/research.md`
- `AGENTS.md` with a one-line `CLAUDE.md` import; upstream has neither

## Upstream sync

Fast-forward `main` to `upstream/main`, then merge `main` into a branch off `local`. Take upstream's version and CHANGELOG head. On conflicts in `.github/release-acceptance.json` take upstream's copy: CI does not check it, and the next downstream release re-records our rows.

## Rollout after merging into `local`

On ubuntu, macmini and MacBook Pro (each has its own install):

1. `agent-reach update`, then `agentbutler -g source sync audichuang/Agent-Reach --skill agent-reach --update --yes`
2. `agent-reach twitter search` and `reddit search` work. ubuntu has no X login, so NEED_LOGIN there is expected
3. `agent-reach browser status` says `backend: cloakbrowser`. A failed CloakBrowser download leaves the host on system Chrome, which X and Reddit refuse while `web read` keeps working; fix with `agent-reach browser setup --retry-cloak`

## Release

- Version: a fourth number on top of upstream's (e.g. `1.6.1.1`, tag `v1.6.1.1`). `update_notice.version_tuple` only parses all-numeric parts, so no `.post` or `+local`
- On a release branch run `python scripts/record_release_acceptance.py` on ubuntu, then from a clone of the same commit on macmini with `--only <channels that failed>` (macmini has the X login ubuntu lacks; rows are kept per source digest) and copy `.github/release-acceptance.json` back
- Actions nobody can test go into `waived` by hand with a reason
- Tag `v<version>` on the merge commit in `local`

## After changing skill text

- Rerun only the `tests/skill_evals/research-depth/` cases that exercise the edited sections, plus one nearby case the old version already passes: `tests/skill_evals/run_live.py --ids …` runs and grades old vs new
- Run them together: about 40 live runs trip Exa's rate limit for an hour, and `web search` then answers from Keenable instead
- Rules an edit must not break are in `evals/agent-reach/must_keep.json` (skillgenie `must_keep.py … --evals-dir evals/agent-reach`; its lint looks only there)
- Record results in `tests/skill_evals/<topic>-<date>.json`
