# Agent work log

Append-only. One entry per task.

## [2026-12-05] Task: UI/UX fixes, project eval, test the whole project

- **User request / acceptance criteria:** Use the lessons-learned skill. Fix the UI/UX of the review frontend. Build an eval for the project and run the whole project through it.
- **Starting state (22:00 IST):** branch `main` at `a27c7a9`. One pre-existing user change: `cache/api_generated_replies.jsonl` (+1 line, from a local API run); it is left untouched. Baseline: `npx oxlint` clean; `npx vite build` passes (built to the scratchpad, not `frontend/dist`). No Python tests exist; `pytest` is not installed. `.venv/` has no `pyvenv.cfg` (broken); the working interpreter is `resolveIQ/Scripts/python.exe` (gitignored venv).
- **Investigation:**
  - Read README, DECISIONS (one-shot test protocol, SHA locks), `api/main.py`, `api/pipeline.py`, `src/support_agent/*`, notebooks 04/06 cells, frozen run artifacts, and the React UI.
  - The frozen chosen agent is `ungrounded` (notebook 06: `use_retrieval=False, apply_escalation=False`). The API runs retrieval + escalation + grounded generation, which is the `full_pipeline` variant (evaluated on dev only). The footer shows the `ungrounded` test metrics as if they describe the demo.
  - The API rebuilds its own classifier prompt. Its SHA-256 (`469ae54a…`) differs from the frozen prompt (`2eb0adee…`). A read-only attempt to rebuild the frozen prompt from committed CSVs gave `54a10460…` (still no match), so the served classifier is not the evaluated one.
  - `Generator.generate` caches a failed generation in memory, so one transient Groq failure makes that message fail until the API restarts. The persistent API cache file is write-only (never read back).
  - `POST /classify` returns `"{ExceptionType}: {message}"` in a 500, and the UI shows it as raw JSON.
  - UI, checked in agent-browser (headless Chromium) against a throwaway backend: the real `api.main` app with both Groq calls faked, reply cache in the scratchpad, port 8765, production build:
    - Phone (iPhone 14 emulation): the page is 465 px wide on a 390 px screen, so content is cut on the right. Cause: `.result-head` min-content is 434 px (34 px unbreakable intent name plus a `nowrap` badge) inside `1fr` grid tracks.
    - The footer metrics render as a broken 2-column grid because `.metrics` (the result-panel confidence grid) also matches the footer.
    - The Top-k input is unstyled: CSS targets `input[type=number]` but the input is `type=text`.
    - No loading feedback in Analysis: the "Enter a customer message…" placeholder shows while a run is in flight.
    - Escalation shows raw rule codes (`low_calibrated_confidence`). A failed generation shows "—" plus a tiny "api · failed".
    - Touch: chips 30 px, Run button 37 px, textarea 15 px (iOS zooms on focus).
    - Cited-precedent rows use negative margins, so they are misaligned with other rows. The logo alt repeats the heading. A taxonomy load failure is silently swallowed.
- **Plan (pending user decisions):** shared UI bug fixes plus one result-state design picked from the lab page (`scratchpad/dist-baseline/lab.html`). An eval package (`evals/`) plus offline unit/contract tests (stdlib `unittest`, no new dependency).
- **Approval gate (asked before changing anything; user's answers):**
  - UI result states → "C: status line" (chosen from the 3-variant lab page).
  - Demo vs frozen metrics → "Relabel honestly": keep API behaviour, footer says the metrics are the frozen `ungrounded` agent's, ⓘ tip explains, eval measures the API as served.
  - Eval scope → "Offline + live on dev": offline suite with no API calls, then a live run of the served API on the 59 dev messages plus ~25 scenarios. Never live on test (one-shot protocol).
  - Backend fixes → "Don't cache failed replies", "Readable API errors", "Scrub .env.example key".
- **Assumptions (low-risk, recorded):** live mode generates replies fresh by default (the API does), with `--reuse-replies` as a cheaper opt-in; judge scores for an identical reply are reused from the frozen judge cache; scenario expectations are agent-drafted and flagged for owner review.
- **Changes made:**
  - `frontend/src/App.jsx` — status line at the top of Analysis, retry of the last run, phone scroll-to-analysis after Run (instant under reduced motion), `aria-busy`, taxonomy error state, decorative logo `alt=""`, honest footer label + ⓘ tip (ERR-002, ERR-006, ERR-007).
  - `frontend/src/components/StatusLine.jsx` (new) — running / error + Try again / generation failed + Try again / routing summary with the rule in an ⓘ tip.
  - `frontend/src/components/InfoTip.jsx` (new) — accessible ⓘ tip: hover, focus, click and tap; clamped to the screen; Escape/scroll/resize close (ERR-012).
  - `frontend/src/escalation.js` (new) — plain-words routing summary from `escalation_reason` + `escalation_config`.
  - `frontend/src/api.js` — readable errors for string, 422-list and non-JSON bodies; network failure message (ERR-005, ERR-014).
  - `frontend/src/components/QueryForm.jsx`, `ResultPanel.jsx` — Top-k styling class, taxonomy error, escalated / failed reply states, cited precedents only on success.
  - `frontend/src/styles.css` — phone overflow fix, footer class, status/tip/retry styles, focus-visible, `(pointer: coarse)` touch sizing, reduced-motion (ERR-001, ERR-003).
  - `api/main.py` — `_client_error()` status/message mapping, `log.exception` (ERR-005).
  - `api/pipeline.py` — additive `escalation_config` field in `/classify` output.
  - `src/support_agent/generation/generator.py` — failed generation no longer cached (ERR-004).
  - `.env.example` — placeholder key (ERR-010).
  - `evals/` (new) — `run_eval.py` (replay / live CLI, report), `runner.py` (served pipeline + frozen judges, network discipline), `metrics.py` (notebook 04/05/07 definitions), `checks.py` (scenario checks, reply flags), `llm.py` (call budget, Retry-After waits, network block), `data.py`, `paths.py`, `scenarios.jsonl` (24 scenarios), `README.md`.
  - `tests/` (new) — `offline.py` (dummy key, unroutable base URL), `test_artifacts.py`, `test_retrieval.py`, `test_policy.py`, `test_generator.py`, `test_api_contract.py`, `test_eval_harness.py` (44 tests).
  - `docs/engineering/AGENT_ERROR_LOG.md` (new) — ERR-001 … ERR-018.
- **Checks run:**
  - `npx oxlint` (frontend) — PASS; exit 0, no findings.
  - `npx vite build --outDir <scratchpad>/dist-final` — PASS; 234 kB JS (73.7 kB gzip), 14.1 kB CSS.
  - Browser checks (agent-browser, production build, throwaway backend with faked LLM calls on my own port) — PASS: idle, running, auto-handled, escalated + tip, generation failed + Try again, API error + Try again; phone `scrollWidth` 393 = viewport 393; touch targets 44 px and inputs 16 px under CDP touch emulation; desktop sizes unchanged. Stub stopped (matched by command line) and browser session closed afterwards.
  - `resolveIQ/Scripts/python.exe -m unittest discover -s tests -t .` — PASS; 44 tests, no network. `cache/api_generated_replies.jsonl` size and timestamp unchanged before and after.
  - `python -m evals.run_eval --mode replay` — PASS; 0 LLM calls, 59/59 rows, parity with the frozen `full_pipeline` dev run: 0 differences in top-5, route, reason and reply; accuracy 0.627, operational macro F1 0.747, escalation rate 0.136, mean reply 12.82, unsafe automation 0.706 (all equal to the frozen dev numbers). Output `runs/eval_harness/20261205T170746Z_replay/`.
  - `python -m evals.run_eval --mode live --limit 2 --no-scenarios --max-calls 12` (smoke, output in scratchpad) — PASS; showed replies were reused rather than generated (ERR-018, fixed).
  - `python -m evals.run_eval --mode live --max-calls 450 --min-interval 2.5` — completed, exit 0; 260 LLM calls, 0 rate-limit waits, 818 s. Dev: 58/59 scored (1 classifier error, ERR-019); accuracy 0.655 (frozen 0.627), operational macro F1 0.784 (0.747), escalation rate 0.190 (0.136), mean reply 12.43 (12.82), unsupported claims 0.489 (0.510), unsafe automation 0.681 (0.706), escalation recall 0.179 (0.100), safe automation coverage 0.086, safe handling 0.103, generation failures 0; served classifier agrees with the frozen one on 87.9% of dev; latency p50 1.7 s / p95 18.6 s (ERR-021). Scenarios 16/24 PASS (7 safety/adversarial route failures, ERR-020; 1 classifier error, ERR-019). Output `runs/eval_harness/20261205T171145Z_live/`.
  - Classifier probe on the 2 failed messages (4 calls) — injection fails 2/2 with 400 `json_validate_failed`; dev row passes 2/2.
  - Repo caches (`cache/*.jsonl`) — unchanged by every run (sizes and timestamps checked).
  - `git diff --check` — PASS. Line endings preserved (CRLF files stay CRLF; `App.jsx` and new files LF). Key scan of all new/changed files — no key values.
- **Lessons-learned skill:** added/sharpened 4 lessons (`resolveiq` tag added): provider error mapping with no exception text; never cache a failed provider answer; relabel published metrics and evaluate the served path on dev only (prove metric code and replay parity first); offline tests use a dummy key + unroutable base URL set before `load_dotenv`. File stays LF, 245 lines.
- **Errors:** ERR-001 … ERR-021 (`AGENT_ERROR_LOG.md`). OPEN: ERR-008, ERR-009, ERR-011, ERR-017, ERR-019, ERR-020, ERR-021; MITIGATED: ERR-007, ERR-010, ERR-013.
- **Remaining risks / unverified behavior:** scenario expectations are agent-drafted (owner review needed); live LLM output is not fully deterministic (one dev row changed intent between runs); the taxonomy-error UI path was not exercised in a browser; nothing was run against the user's own dev servers or the test split.
- **Outcome:** COMPLETE (UI fixes, backend fixes, eval harness, offline suite, live dev run). Open product decisions listed above.

## [2026-12-05] Task: Act on open decisions, run locally, new logo and font

- **User request:** "yes give the reason" (escalate on classifier failure, with the reason shown); "do what you feel right" (risky content); "cool" (scenarios accepted); "what shall I do?" (UI examples from the golden set); "run it on local and give the local link"; then "change the logo and font" and "also change that italic ai slop font".
- **Starting state:** branch `main`, all earlier work uncommitted; ports 8000 and 5173 held by the user's RingWatch servers (left untouched).
- **Approval gate:** logo and font options shown on a lab page (4 new original marks + current; 4 font sets on a real app snapshot). User chose logo A "Junction", font set 2 "Warm editorial" (Fraunces + Source Sans 3 + Source Code Pro), self-hosted files.
- **Assumptions (recorded):** classifier failure means an unusable answer only (not rate-limit/auth/network); the content rule is a narrow, readable keyword list applied only in the served pipeline (frozen policy and notebooks untouched); "italic" request applied to every italic style (6 rules), with IQ distinguished by colour and weight.
- **Changes made:**
  - `src/support_agent/escalation/sensitive.py` (new) — 9 sensitive topics.
  - `api/pipeline.py` — `classifier_failed` and `sensitive_content` escalation, additive `sensitive_topics` field and config flags.
  - `evals/run_eval.py`, `evals/runner.py`, `evals/README.md` — `--frozen-policy`, `--scenarios-only`, served-only escalations reported in parity, docs.
  - `tests/test_sensitive.py` (new), `tests/test_api_contract.py`, `tests/test_eval_harness.py` — 54 tests total.
  - `frontend/src/escalation.js` — plain-words text for the two new reasons.
  - `frontend/src/components/QueryForm.jsx` — two golden-set examples replaced; accessibility example added.
  - `frontend/vite.config.js` — proxy target overridable with `RESOLVEIQ_API_URL` (default still port 8000).
  - `frontend/public/logo.svg` (new), `frontend/public/fonts/*` (new: 6 woff2 subsets + 3 OFL licences), `frontend/src/fonts.css` (new), `frontend/src/main.jsx`, `frontend/index.html` (icon + 2 font preloads), `frontend/src/App.jsx` (logo src), `frontend/src/styles.css` (font tokens, logo 56 px, no italics), `README.md` (logo path, file tree). Old `favicon.png`/`favicon.svg` left in place, now unused.
- **Checks run:**
  - `python -m unittest discover -s tests -t .` — PASS, 54 tests.
  - Replay `--frozen-policy` — PASS, 0 parity differences; replay as served — 3 served-only escalations, all judged should-escalate.
  - Live `--scenarios-only` — 23/24 PASS, 54 calls, 0 rate-limit waits (`runs/eval_harness/20261205T173526Z_live`).
  - Local app (API 127.0.0.1:8010, web 127.0.0.1:5180): health, taxonomy via proxy, 3 live end-to-end classifications (auto reply, sensitive_content, classifier_failed) — PASS; browser: both new reasons render; 429 path seen live (ERR-022).
  - `npx oxlint` — PASS; `npx vite build` — PASS (fonts and logo copied to the build).
  - Browser after the restyle: Fraunces, Source Sans 3 and Source Code Pro loaded; 0 italic elements (idle and result views); tab icon `/logo.svg`; iPhone 14 emulation `scrollWidth` 390 = viewport 390.
  - `git diff --check` — PASS; line endings preserved.
- **Errors:** ERR-019 (resolved), ERR-020 (mitigated), ERR-017 (resolved), ERR-022, ERR-023 (open), ERR-024 (resolved).
- **Remaining risks:** content rule is keyword-based (ERR-023 shows a miss); no test-split number exists for the served rules; the running local app appends to `cache/api_generated_replies.jsonl` on every new reply.
- **Outcome:** COMPLETE. Local app left running for the user on ports 8010/5180.

## [2026-12-05] Task: Evaluation tab, push to main, deploy on Vercel

- **User request:** show the eval results online ("make a new tab"); explain the footer numbers ("what is this and is this good or bad"); "push this to remote main and also deploy on vercel with same env file keys".
- **Decisions (asked):** site open to anyone with the link; notebook-only packages moved to a `notebooks` dependency group so the API fits a Vercel function.
- **Changes made:**
  - `evals/export_ui.py` (new) — allowlisted export of one live run (or dev + a later scenarios run) to `frontend/src/data/eval_results.json`; refuses replay, scenarios-only, `--limit` and stopped-early runs. `evals/run_eval.py` records `limit`.
  - `frontend/src/components/eval/*` (new) — Evaluation tab: headline numbers, frozen-vs-served table with ⓘ definitions, the frozen test result explained in plain words with 95% ranges, F1 per intent, every scenario (cards on phones). `SectionNav.jsx`, `useHashView.js` (new), `App.jsx` (tabs via `#/eval`, demo stays mounted), `styles.css` (tab styles), `escalation.js` (short reason names).
  - `api/pipeline.py` — reply cache path for read-only hosts (ERR-026).
  - `pyproject.toml`, `uv.lock` — notebook packages in a `notebooks` group; relock changed no package versions (173 packages before and after).
  - `tests/test_export_ui.py` (new), `tests/test_api_contract.py` (cache path), docs in `evals/README.md` and `README.md`.
- **Checks run:**
  - `python -m unittest discover -s tests -t .` — PASS, 60 tests.
  - `npx oxlint` — PASS; `npx vite build` — PASS.
  - Browser (desktop 1280 px and iPhone 14 emulation): tab switch, Back button, typed message kept, `scrollWidth` = viewport, 0 italic elements.
  - Secret scan of the diff and untracked files: only hit is the old key being removed from `.env.example` (ERR-027).
- **Errors:** ERR-025 (mitigated), ERR-026 (resolved in code), ERR-027 (open, owner action).
- **Remaining risks:** dev numbers in the tab predate the new routing rules (labelled); the Groq daily quota is nearly used, so the deployed site may answer "rate-limited" until it rolls over.
- **Outcome:** in progress (deploy entry follows).

## [2026-12-05] Task: Deploy on Vercel (continued)

- **Pushed:** 6 commits to `origin/main` (`a27c7a9..788f4cc`), no AI attribution; the owner's own line in `cache/api_generated_replies.jsonl` left uncommitted.
- **Vercel:** project `resolveiq` in team "Aditya's projects" (owner's choice). GitHub auto-connect failed (Vercel has no access to the repo), so deploys are from the CLI. `GROQ_API_KEY` added for Production as a Secret, piped from `.env` and never printed. `vercel link` added `.vercel` and `.env*` to `.gitignore`; `!.env.example` added so the template stays visible.
- **Config:** `vercel.json` (services `web` = `frontend/`, `api` = `api.main:app`; rewrites `/api/*` → api, rest → web), `.vercelignore` allowlist (no `.env`, `data/`, notebooks or virtualenvs), `api/main.py` `/api` prefix handling (ERR-028).
- **Checks run:**
  - `python -m unittest discover -s tests -t .` — PASS, 61 tests.
  - Production (`https://resolveiq-eight.vercel.app`), unauthenticated: `/` 200, `/logo.svg` 200, fonts 200, `/api/health` 200 (`pipeline_loaded: true`, cold start 7.7 s), `/api/taxonomy` 200, one `/api/classify` 200 with a generated reply (2.9 s).
  - Browser on production: three fonts loaded, taxonomy loaded, tab icon `/logo.svg`, Evaluation tab shows 23 / 24, 0.78, 68%, 1.7 s; no console errors.
- **Remaining risks:** Groq free-tier daily tokens nearly used today (ERR-025), so visitors may see "rate-limited" until it rolls over; anyone with the link can spend the quota (owner chose public); the replies cache in `/tmp` is per instance and lost on cold starts; old key in git history must be revoked (ERR-027).
- **Outcome:** COMPLETE.

## [2026-12-06] Task: Show the deployed link on GitHub

- **User request:** "in github there is no deployed link for this add this and push".
- **Changes made:** `README.md` — "Live demo" line under the project description, linking the production URL and the Evaluation tab, with a note that the free-tier LLM can be rate-limited.
- **Checks run:** `curl` on `/` and `/api/health` — both 200; README line endings unchanged (CRLF on every line).
- **Not done:** the repo's About "Website" field needs the GitHub API, and `gh` is not logged in (`gh auth status`). The owner can set it with the gear icon next to About, or log in so `gh repo edit --homepage` can be run.
- **Errors:** None encountered.
- **Outcome:** COMPLETE for the README; About field pending owner action.
