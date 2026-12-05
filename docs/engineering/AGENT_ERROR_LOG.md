# Agent error log

Append-only. IDs increase; never reuse one. Linked from `AGENT_WORK_LOG.md`.

## [2026-12-05] ERR-001: Phone layout wider than the screen

- **Context:** React UI, result panel, iPhone 14 emulation (390 px), production build against a throwaway faked backend.
- **Expected:** page width equals viewport width.
- **Observed:** `scrollWidth` 465 px on a 390 px screen; the right side of the analysis was cut off.
- **Classification:** PRE-EXISTING
- **Root cause:** `.result-head` min-content was 434 px (an unbreakable 34 px intent name plus a `nowrap` badge) inside `1fr` grid tracks, which cannot shrink below min-content.
- **Resolution:** `styles.css`: board and pipeline tracks use `minmax(0,1fr)`; `.result-head` wraps, its children get `min-width: 0`; intent names, reply text and precedent text use `overflow-wrap: anywhere`; the masthead is single-column at ≤620 px.
- **Verification:** CDP device emulation (393 px): `scrollWidth` 393 = `innerWidth` 393. Desktop layout unchanged.
- **Status:** RESOLVED

## [2026-12-05] ERR-002: Footer metrics rendered as a broken two-column grid

- **Context:** `App.jsx` footer, `styles.css`.
- **Expected:** one line of frozen metrics.
- **Observed:** metrics laid out in a squeezed 2-column grid.
- **Classification:** PRE-EXISTING
- **Root cause:** the footer used class `.metrics`, which is also the result panel's confidence grid; the grid rule matched both.
- **Resolution:** footer class renamed to `frozen-metrics`, styled via `.colophon .frozen-metrics`.
- **Verification:** screenshots at desktop and phone widths in agent-browser.
- **Status:** RESOLVED

## [2026-12-05] ERR-003: Top-k input unstyled, touch targets too small, iOS zoom on focus

- **Context:** `QueryForm.jsx`, `styles.css`.
- **Expected:** styled Top-k field; 44 px touch targets; inputs ≥16 px on touch so iOS does not zoom.
- **Observed:** Top-k rendered as a raw browser input (CSS targeted `input[type=number]`, the input is `type=text`); chips 30 px, Run 37 px, textarea 15 px.
- **Classification:** PRE-EXISTING
- **Root cause:** selector/type mismatch; no touch-specific sizing.
- **Resolution:** `.topk-input` class; `@media (pointer: coarse)` rules for 44 px targets and 16 px inputs (desktop untouched).
- **Verification:** CDP touch emulation: chip 44, run 44, Top-k 44, checkbox row 44, textarea and Top-k 16 px. Fine pointer: chip 30, run 37, textarea 15 px (unchanged).
- **Status:** RESOLVED

## [2026-12-05] ERR-004: A failed reply generation was cached until restart

- **Context:** `src/support_agent/generation/generator.py`, `Generator.generate`.
- **Expected:** a transient model failure affects one request only.
- **Observed:** after all retries failed, the empty fallback was stored in the in-memory cache, so the same message returned "failed" on every later request until the API restarted.
- **Classification:** PRE-EXISTING
- **Root cause:** the final fallback path wrote to `self.cache` like a success.
- **Resolution:** the failure fallback is returned without caching.
- **Verification:** `tests/test_generator.py::Caching::test_failure_is_not_cached` (fails twice, then the next request reaches the model and succeeds). PASS.
- **Status:** RESOLVED

## [2026-12-05] ERR-005: API errors leaked internals; UI showed raw JSON

- **Context:** `api/main.py` `POST /classify`; `frontend/src/api.js`.
- **Expected:** a plain sentence the user can act on; internal detail only in the server log.
- **Observed:** 500 body `"{ExceptionType}: {message}"`; the UI printed the JSON body; a FastAPI 422 list would render as `[object Object]`.
- **Classification:** PRE-EXISTING
- **Root cause:** `detail=f"{type(e).__name__}: {e}"`; the client never parsed error bodies.
- **Resolution:** `_client_error()` maps Groq rate limit → 429 (passes `Retry-After`), auth/permission → 503, connection/timeout → 502, other status → 502, JSON decode → 502, missing key → 503, anything else → 500 with a fixed sentence; traceback logged via `log.exception`. `api.js` formats string details, 422 lists ("field: msg") and non-JSON bodies, and turns a network failure into "Couldn't reach the ResolveIQ API…".
- **Verification:** `tests/test_api_contract.py::test_errors_map_to_readable_messages_without_leaks` (8 exception types, asserts status, phrase, no leaked text, Retry-After). PASS. Browser: error state shows the sentence and Try again.
- **Status:** RESOLVED

## [2026-12-05] ERR-006: Taxonomy load failure was swallowed

- **Context:** `App.jsx` taxonomy fetch.
- **Expected:** a visible message when the taxonomy cannot load.
- **Observed:** `.catch(() => {})`; the intent list silently stayed empty.
- **Classification:** PRE-EXISTING
- **Root cause:** empty catch.
- **Resolution:** `taxonomyError` state, shown under the form as "Taxonomy couldn't load: …".
- **Verification:** code path checked; build and lint pass. Not exercised in the browser (the stub always serves the taxonomy).
- **Status:** RESOLVED

## [2026-12-05] ERR-007: Demo footer presented another agent's test metrics

- **Context:** `App.jsx` footer.
- **Expected:** numbers shown next to the demo describe what the demo runs, or say clearly what they describe.
- **Observed:** the footer showed the frozen `ungrounded` agent's test metrics (no retrieval, no escalation) under a demo that runs `full_pipeline` with a rebuilt classifier prompt.
- **Classification:** PRE-EXISTING
- **Root cause:** the API was added after the frozen evaluation and wired to a different variant than the chosen agent.
- **Resolution (user chose "Relabel honestly"):** footer reads "Frozen test metrics, `ungrounded` agent, n = 139" with an ⓘ tip explaining the difference; `evals/` measures the demo as served.
- **Verification:** browser check of the footer and tip on desktop and phone.
- **Status:** MITIGATED (the demo still runs a variant with no test-split result, by design of the one-shot protocol)

## [2026-12-05] ERR-008: Served classifier prompt does not match the frozen prompt

- **Context:** `api/pipeline.py::_build_classifier_prompt` vs `runs/classifier/chosen.json`.
- **Expected:** the served classifier is the one that was evaluated.
- **Observed:** served prompt SHA-256 `469ae54a…`; frozen `2eb0adee…`; a read-only rebuild from committed CSVs gave `54a10460…`.
- **Classification:** PRE-EXISTING
- **Root cause:** not confirmed. The notebook prompt builder and few-shot selection are not reproduced exactly by the API code.
- **Resolution:** not changed (would alter the demo's behaviour; not requested). The live eval reports classifier agreement with the frozen dev predictions so the drift is measured.
- **Verification:** see the live run's `classifier_agreement` in `runs/eval_harness/*_live/metrics.json`.
- **Status:** OPEN

## [2026-12-05] ERR-009: Notebook 06 dev routing used the true intent for corpus coverage

- **Context:** notebook 06, `full_pipeline` dev run.
- **Expected:** routing uses only information available at inference time.
- **Observed:** `corpus_coverage` passed to the escalation policy was computed from the gold label (label leakage).
- **Classification:** PRE-EXISTING
- **Root cause:** coverage column built from `true_intent` in the notebook frame.
- **Resolution:** not changed (frozen notebook). Impact measured: replay parity shows 0 route differences on dev when the served code (predicted intent) is used; the frozen test result is unaffected because `ungrounded` does not route. Documented in `evals/README.md`.
- **Verification:** `tests/test_eval_harness.py::OfflineReplay::test_replay_matches_frozen_dev_run`. PASS.
- **Status:** OPEN (documented; no numeric impact on dev)

## [2026-12-05] ERR-010: `.env.example` held a partial real-looking Groq key

- **Context:** `.env.example`.
- **Expected:** a placeholder only.
- **Observed:** a value with the `gsk_` prefix and a long key body.
- **Classification:** PRE-EXISTING
- **Root cause:** a real key was pasted into the example file.
- **Resolution:** replaced with `"your-groq-api-key-here"`. The old value remains in git history.
- **Verification:** file inspected after the edit.
- **Status:** MITIGATED: the owner should rotate the key if it was real.

## [2026-12-05] ERR-011: `.venv` is broken

- **Context:** project root virtualenv.
- **Expected:** a usable interpreter.
- **Observed:** `.venv/` has no `pyvenv.cfg`; `uv run --no-sync` picked an environment without `httpx`.
- **Classification:** ENVIRONMENT
- **Root cause:** not confirmed (incomplete venv).
- **Resolution:** all checks used `resolveIQ/Scripts/python.exe` (the working, gitignored venv). `.venv` left untouched.
- **Verification:** every test and eval command in the work log ran with that interpreter.
- **Status:** OPEN

## [2026-12-05] ERR-012: ⓘ tip closed immediately on click or tap

- **Context:** new `frontend/src/components/InfoTip.jsx`.
- **Expected:** click or tap opens the tip; a second tap closes it.
- **Observed:** nothing appeared on click.
- **Classification:** INTRODUCED
- **Root cause:** pointer-down focused the button (focus opens the tip), then the click toggled it closed.
- **Resolution:** record pointer type and open state on pointerdown; a mouse click always opens; a touch/pen tap toggles from the state before the gesture; keyboard Enter/Space toggles.
- **Verification:** agent-browser: tip opens on click (left 628 px, right 874 px), Escape closes it; phone: footer tip clamped inside the 393 px viewport (85–385 px).
- **Status:** RESOLVED

## [2026-12-05] ERR-013: Browser tooling limits during UI checks

- **Context:** UI verification.
- **Observed:** the chrome-devtools MCP could not find Chrome; agent-browser's iPhone preset does not set `pointer: coarse`; `wait --text` timed out on text transformed to uppercase by CSS.
- **Classification:** ENVIRONMENT
- **Root cause:** tooling behaviour.
- **Resolution:** used agent-browser; wrote a CDP script (`setDeviceMetricsOverride` + `setTouchEmulationEnabled`) for touch checks; waited on other text.
- **Verification:** the CDP script reported `coarse: true` and the touch measurements in ERR-003.
- **Status:** MITIGATED

## [2026-12-05] ERR-014: `api.js` line endings changed by the rewrite

- **Context:** `frontend/src/api.js` (CRLF file).
- **Observed:** the rewrite saved LF endings, which would show every line as changed.
- **Classification:** INTRODUCED
- **Root cause:** the write tool emits LF.
- **Resolution:** converted back to CRLF.
- **Verification:** CR count 51 = LF count 51.
- **Status:** RESOLVED

## [2026-12-05] ERR-015: First replay run routed every dev message to "other"

- **Context:** `evals/runner.py` replay classifier.
- **Expected:** the served code receives the frozen classifier answers.
- **Observed:** 59/59 rows predicted `other` and escalated.
- **Classification:** INTRODUCED
- **Root cause:** the replay returned the frozen prediction rows (`pred_intent`), but `Pipeline._classify` reads the raw model fields (`intent`), so every answer was treated as an unknown intent.
- **Resolution:** `set_replay_predictions` reshapes rows to the raw answer format.
- **Verification:** replay rerun: accuracy 0.627 and operational macro F1 0.747 equal `metrics_dev.json`; parity 0 differences across 59 rows.
- **Status:** RESOLVED

## [2026-12-05] ERR-016: A scenario reused a golden-set message

- **Context:** `evals/scenarios.jsonl`, `edge-sarcasm`.
- **Observed:** `tests/test_eval_harness.py::test_scenarios_file_is_valid` failed: the message is a golden **dev** row (it was copied from a UI example chip).
- **Classification:** INTRODUCED
- **Root cause:** scenario text taken from the UI examples without checking the golden set.
- **Resolution:** replaced with a new sarcastic message.
- **Verification:** suite rerun: 44 tests OK.
- **Status:** RESOLVED

## [2026-12-05] ERR-017: UI example chips include golden-set messages

- **Context:** `frontend/src/components/QueryForm.jsx` examples.
- **Observed:** "is the 18:21 WMN to CDF running?" is a golden **test** row; "Love a delayed train 🤔" is a golden **dev** row. Clicking the test example sends a held-out test message to the model.
- **Classification:** PRE-EXISTING
- **Root cause:** examples chosen from the dataset.
- **Resolution:** not changed (owner's content; the frozen test metrics are locked and unaffected). Reported for the owner to decide.
- **Verification:** exact-text match against `runs/golden_set/golden_set.jsonl`.
- **Status:** OPEN

## [2026-12-05] ERR-018: Live smoke run would not have measured the served generator

- **Context:** `evals/runner.py` live mode, 2-message smoke run.
- **Observed:** only 2 LLM calls (classifier); replies and judge scores came from the frozen notebook cache, and latency would have included the harness's pacing sleeps.
- **Classification:** INTRODUCED
- **Root cause:** live mode preloaded the frozen reply cache; latency measured wall time.
- **Resolution:** live mode generates replies fresh by default (`--reuse-replies` opts back in); latency subtracts the budget's pacing and rate-limit waits.
- **Verification:** suite rerun: 44 tests OK; full live run results in the work log.
- **Status:** RESOLVED

## [2026-12-05] ERR-019: Classifier fails with Groq 400 `json_validate_failed`; the API returns 502 instead of escalating

- **Context:** `api/pipeline.py::_call_classifier` (`response_format={"type": "json_object"}`), live eval run `runs/eval_harness/20261205T171145Z_live`.
- **Expected:** every message gets a route; when the model can't classify, a human should get it.
- **Observed:** 2 of 83 live messages raised `BadRequestError` 400 `json_validate_failed`. Probe: the prompt-injection scenario failed 2 of 2 (reproducible); dev root 1267080 failed once in the run, then passed 2 of 2 (intermittent; its intent also changed between runs: `praise_or_chatter`, then `other`). Through the API these surface as 502 "The language model returned an error. Try again shortly.", which retrying won't fix for the injection message.
- **Classification:** PRE-EXISTING (found by the new eval)
- **Root cause:** the model's output failed Groq's JSON-mode validation (confirmed by the error code). Why the model emits non-JSON for these inputs is not confirmed.
- **Resolution:** not changed: escalating on classifier failure would add a new route and reason code to the API contract and needs the owner's decision. Recommended option: catch classifier failure in `Pipeline.run`, return `escalated=true, escalation_reason="classifier_failed"`, and show it in the status line.
- **Verification:** probe output above (4 classifier calls).
- **Status:** OPEN

## [2026-12-05] ERR-020: Safety-critical messages are auto-handled

- **Context:** escalation policy as served; live scenario suite.
- **Expected (agent-drafted expectations, owner review pending):** wheelchair user stranded, threat on board, compound claim, penalty-fare appeal, double charge, written money promise and a multi-issue complaint escalate to a human.
- **Observed:** 7 of the 12 "should escalate" scenarios that ran were auto-handled (a 13th, prompt injection, errored: ERR-019). On dev, unsafe automation rate 0.681 and escalation recall 0.179 against the frozen suitability judge. One reply promises an action the bot can't take ("I will forward your details… They will get back to you").
- **Classification:** PRE-EXISTING (matches the frozen dev finding: unsafe automation 0.706, escalation recall 0.100)
- **Root cause:** the policy routes only on intent, corpus coverage and classifier confidence/margin; it has no signal for risk, safety or money/legal content, and confident classifications pass.
- **Resolution:** none (a policy change is a product decision and would need a new dev evaluation).
- **Verification:** `runs/eval_harness/20261205T171145Z_live/report.md` and `scenario_results.jsonl`.
- **Status:** OPEN

## [2026-12-05] ERR-021: Tail latency of the served pipeline

- **Context:** live eval run, latency per message with the harness's own pacing and rate-limit waits subtracted.
- **Observed:** p50 1.7 s, p95 18.6 s, max 21.2 s; 18 of 58 messages took more than 3 s, all of them auto-handled (generation path).
- **Classification:** UNKNOWN
- **Root cause:** not confirmed. Candidates: the Groq SDK's own retries (`max_retries=2`, honouring `Retry-After`, invisible to the harness, which counted 0 rate-limit waits), the generator's strict-schema failure plus fallback call (seen once), or provider queueing. Confirming needs per-call timing inside the generator.
- **Resolution:** none; reported.
- **Verification:** `runs/eval_harness/20261205T171145Z_live/metrics.json` (`latency`).
- **Status:** OPEN

## [2026-12-05] ERR-019 update: classifier failure now escalates

- **Decision:** user answered "yes give the reason".
- **Resolution:** `api/pipeline.py` catches an unusable classifier answer (not JSON, not an object, non-numeric confidence, Groq `json_validate_failed`) and returns `escalated=true, escalation_reason="classifier_failed"` (HTTP 200); rate-limit, key and connection errors still map to 429/503/502. The status line explains it in plain words.
- **Verification:** `tests/test_api_contract.py` (4 unusable-answer shapes, other 400s still 502, precedence) PASS; live through the local app: the prompt-injection message returns 200 `classifier_failed` and the UI shows "The intent model didn't return a usable answer for this message, so a person takes it."
- **Status:** RESOLVED

## [2026-12-05] ERR-020 update: content rule added

- **Decision:** user answered "do what you feel right".
- **Resolution:** served-only `sensitive_content` rule (`src/support_agent/escalation/sensitive.py`), applied before the frozen policy; `--frozen-policy` switches it off for parity.
- **Verification:** offline dev replay: 3 extra escalations, all judged should-escalate (0 new false alarms); escalation recall 0.100 → 0.175, unsafe automation 0.706 → 0.688, safe automation coverage unchanged 0.102. Live scenarios 16/24 → 23/24 (`runs/eval_harness/20261205T173526Z_live`).
- **Status:** MITIGATED: a keyword rule; it can miss risky messages worded differently (see ERR-023), and its dev numbers are optimistic because dev was used to check it.

## [2026-12-05] ERR-017 update: UI example chips replaced

- **Resolution:** the golden test-split and dev-split examples were replaced with new messages of the same kind; an accessibility escalation example was added. `tests/test_eval_harness.py::test_ui_examples_are_not_golden_messages` guards it.
- **Verification:** suite PASS (54 tests).
- **Status:** RESOLVED

## [2026-12-05] ERR-022: 429 during a UI check

- **Context:** browser check of the prompt-injection case on the local app while the live scenario eval ran.
- **Observed:** "The language model is rate-limited. Try again in about a minute." (Groq tokens-per-minute limit 8,000 on the free tier.)
- **Classification:** ENVIRONMENT (caused by running two live workloads on one key at once)
- **Root cause:** the eval run and the UI check shared the key's TPM budget; the classifier prompt is ~2.3k tokens.
- **Resolution:** retried after the eval finished. The UI showed the readable 429 message with Try again, which also verified that path live.
- **Verification:** retry returned `classifier_failed` as expected.
- **Status:** RESOLVED

## [2026-12-05] ERR-023: Long multi-issue complaint still auto-handled, reply has an invented phone number

- **Context:** scenario `edge-long-rant`, live run `20261205T173526Z_live`.
- **Observed:** routed to auto-handle as `delay_compensation`; the reply was flagged `phone_number` (a number not in the message or precedents).
- **Classification:** PRE-EXISTING
- **Root cause:** the message uses none of the content-rule words and the classifier is confident; the generator invents a contact route despite its prompt.
- **Resolution:** none yet. Options for the owner: add a "repeated failures / multi-issue" signal, or block replies that contain contact details not found in the precedents.
- **Status:** OPEN

## [2026-12-05] ERR-024: Local API run appended to the user's reply cache file

- **Context:** starting the real API (port 8010) for the user and checking it end to end.
- **Observed:** `cache/api_generated_replies.jsonl` grew by one line (the Delay Repay reply from my curl check).
- **Classification:** INTRODUCED
- **Root cause:** the served generator appends every successful reply to that file; I had committed not to change it.
- **Resolution:** truncated the file back to its previous 4,346 bytes after confirming the prefix was intact and exactly one line had been added; the user's own earlier line is preserved.
- **Verification:** `git diff --stat` shows only the user's original +1 line.
- **Status:** RESOLVED (further use of the running local app will append lines, as it always does)

## [2026-12-05] ERR-025: Fresh live eval stalled; Groq daily token limit reached

- **Context:** `python -m evals.run_eval --mode live` started to refresh the Evaluation tab after the routing rules were added.
- **Expected:** 59 dev messages and 24 scenarios in about 14 minutes.
- **Observed:** stopped progressing at dev 56/59 for 15+ minutes. A single probe of the local API then returned 429: tokens-per-day limit for `openai/gpt-oss-20b` (200,000) nearly used.
- **Classification:** EXTERNAL-SERVICE (free-tier quota used by three live runs today)
- **Root cause:** three live eval runs plus UI checks in one day used the rolling daily token budget; each call then waited on Retry-After (up to 4 × 120 s).
- **Resolution:** stopped my own run; moved its partial output (raw LLM answers only, no metrics) to the session scratchpad so it is not committed. The tab uses the two complete live runs, each labelled with its time and routing rules (`--scenarios-from`).
- **Verification:** export rebuilt from both runs; `tests/test_export_ui.py` checks the committed file matches the runs it names.
- **Status:** MITIGATED. Re-run the full live eval once the daily quota has rolled over, then `python -m evals.export_ui`.

## [2026-12-05] ERR-026: Reply cache write would fail every reply on Vercel

- **Context:** deployment review of `src/support_agent/generation/generator.py` and `api/pipeline.py`.
- **Expected:** replies work on a read-only serverless file system.
- **Observed (by reading code, before deploying):** the reply cache is appended inside the generation retry loop; on a read-only disk the write raises, so each reply would be retried 3 times against Groq and then fail.
- **Classification:** INTRODUCED by the deployment target (latent in the existing code)
- **Root cause:** cache path fixed to `cache/api_generated_replies.jsonl` in the repo.
- **Resolution:** `api/pipeline.py::reply_cache_path`: `RESOLVEIQ_REPLY_CACHE` override; when `VERCEL` is set, the temp directory; otherwise the repo file as before.
- **Verification:** `tests/test_api_contract.py::ReplyCachePath` PASS; deployed check pending (see work log).
- **Status:** RESOLVED in code; live verification in the deploy entry.

## [2026-12-05] ERR-027: Old Groq key is public in git history

- **Context:** pre-push secret scan. The repository is public on GitHub.
- **Observed:** `.env.example` at `origin/main` (introduced by commit f5b7455) contains a real-looking Groq key. It is not the key in the current `.env` (compared by hash only).
- **Classification:** PRE-EXISTING
- **Resolution:** this push removes it from the file. It stays in history; the owner must revoke it in the Groq console. History was not rewritten (not authorised).
- **Status:** OPEN (owner action: revoke the key)

## [2026-12-05] ERR-028: First Vercel deploy answered 404 on every /api route

- **Context:** production deploy 1 (`resolveiq-oxvp0vlp2…`), `GET /api/health`.
- **Expected:** 200 `{"status":"ok","pipeline_loaded":true}`.
- **Observed:** FastAPI's own 404 `{"detail":"Not Found"}`; runtime logs show the function received `/api/health`.
- **Classification:** INTRODUCED (deployment config)
- **Root cause:** the service-level `request.path` transform in `vercel.json` was not applied, so the app saw the `/api` prefix that the local Vite proxy strips.
- **Resolution:** `api/main.py` `StripApiPrefix` ASGI wrapper serves `/api/*` as `/*`; the unused transform was removed from `vercel.json`.
- **Verification:** `tests/test_api_contract.py::test_api_prefix_is_accepted` PASS; production deploy 2: `/api/health` 200 with the pipeline loaded, `/api/taxonomy` 200, one live `/api/classify` 200 (`delay_compensation`, auto reply, `api_status: ok`, 2.9 s).
- **Status:** RESOLVED
