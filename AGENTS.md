# Agent Reach (private downstream)

Private downstream of Panniantong/Agent-Reach: one read-only CLI that gives AI agents search and read access to internet platforms. `local` is the deployment branch; `main` only mirrors upstream.

## Working here

- PRs target `local`; the agent merges them (merge commit) once review and CI pass. Commit messages: `type(scope): 訊息` in Traditional Chinese (CONTRIBUTING.md's English rule is upstream's)
- Dev install: `uv venv && uv pip install -c constraints.txt -e '.[dev]'`. Keep it out of the user's real `~/.agent-reach`
- `pytest -q` and `ruff check` must be clean before a commit; also run `mypy agent_reach` before a PR, because CI does
- After touching `agent_reach/skill/` or any channel, run `python scripts/render_skill.py`: `.aghub/agent-reach/` is generated and is the copy users get
- To live-test a channel that shells out (e.g. firecrawl), call its backend method under the real HOME: the CLI writes `~/.agent-reach/state.json` and has no state-dir override, while a fake HOME breaks npx-launched MCP servers
- Channels only route to public APIs and CLIs; never patch an upstream tool's source

## Easy to break

- Agents using the skill almost never open its references (0 reads in 42 loads), so a rule they must follow in normal use belongs in `SKILL.md`; references hold details. `SKILL.md` and `SKILL_en.md` change together
- `.aghub/` must sort before `agent_reach/`: aghub keeps the first skill it sees with a name, and anywhere later loses to the raw template
- Code that differs from upstream on purpose is listed in `docs/downstream-maintenance.md`; check it before "simplifying" odd code in `channels/`, `backends/`, `runtime/manage.py` or `runtime/session_reuse.py`

Read `docs/downstream-maintenance.md` when merging into `local` (rollout to three hosts), releasing, syncing upstream, or changing skill text (which evals to rerun).
