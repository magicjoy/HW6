# 오늘 뭐 먹지: implementation plan, before code

## Product
Recommend breakfast, lunch and dinner from a curated Korean menu catalog. Remember
meals actually eaten and menus unavailable for delivery. Improve variety across staples,
cooking methods, main ingredients and vegetable inclusion. Do not promise nutritional adequacy.

## First release
Three screens in one responsive application: recommendations, meal history, exclusions.
Select a date and meal, record/change/delete meals, exclude/restore menus, and refresh
recommendations. One signed browser identity owns its data; no shared global meal board.
No delivery platform integration, location lookup, payments or account registration.

## Architecture
Flask application factory; SQLite repository; plain HTML/CSS/JavaScript; Waitress.
`app/rules.py`: pure eligibility and scoring; `app/catalog.py`: curated data;
`app/llm.py`: injectable OpenAI-compatible transport and output validation;
`app/store.py`: persistence and ownership; `app/web.py`: API and browser identity.

## Rules to test first
1. If a menu is excluded, it cannot be recommended; restoring it makes it eligible.
2. If a menu was eaten on the selected date, it cannot be recommended on that date.
3. If breakfast/lunch precede the target meal, matching staples/methods/ingredients
   lose points. Later meals and future dates cannot influence that score.
4. If earlier meals contain no vegetables, vegetable-containing candidates gain points.
5. Breakfast-suitable meals gain points at breakfast; recent prior days lose repetition points.
6. If every menu is ineligible, return an empty result without changing exclusions or calling LLM.
7. LLM IDs must be unique allowed candidate IDs and reasons must be nonempty bounded strings.
8. Invalid JSON is retried once; transport failure/missing configuration/invalid output falls back.
9. Generating a recommendation never records a meal. One record per date/meal can be replaced.
10. Records and exclusions survive an app restart; another browser cannot read/change them.

## Explicit score, v1 (current fallback and candidate preselection)
Start 50. Breakfast suitability +12 / otherwise -10 (breakfast only).
For each prior meal that day: same staple -12, method -10, main ingredient -8.
If earlier meals exist and none includes vegetables: vegetable candidate +14.
For each identical menu eaten in the previous 7 days: -5.
Eligibility uses all recorded meals on the selected date; scoring uses only preceding slots.
Sort by score descending, then stable ID. Refresh can rotate selections among the best 9.
Tags describe representative recipes, not measured nutrients or allergen guarantees.

## LLM contract
Server supplies attributes of eligible candidates and browser-owned meal history, with an explicit JSON contract.
LLM chooses up to 3 from that pool and writes short reasons. Server keeps trusted menu
names/tags. AI scores now follow the scoring extension below. Missing key/base URL/model uses deterministic top-ranked fallback.
One retry only for non-JSON output; no unbounded retry. Record calls, failures, rejected
items and fallbacks. Actual model smoke test is separate from offline test suite.
FACTCHAT_API_KEY, LLM_BASE_URL and LLM_MODEL are environment settings; endpoint/model
must come from the user's ChatKHU settings, not a guessed URL.

## TDD and Git sequence
Initial docs on main, then `codex/meal-planner`. Separate test and implementation commits:
eligibility, score, LLM contract, persistence/API. Preserve commits when merging PR.
Record actual RED/GREEN commands and counts in docs/evidence.md.

## Delivery
GitHub-hosted Ubuntu runner: test -> build image -> deploy. PRs run offline tests only;
main deploys immutable commit image. Select hosting with user; prepare Docker volume,
health/version verification and rollback. Registry/deploy secrets never enter test job.
Do not spend money or create hosting accounts without user instruction.

## Review and submission
After working implementation, three subagents review correctness/security/deployment;
save findings and test-first fixes. Capture blocked pipeline, successful pipeline, actual UI.
README documents setup; report is 2 pages with rules/tests, fallback and acted-on review.
Deadline in tutorial: 2026-12-09 23:59:59 Asia/Seoul.

## Deployment decision, 2026-12-09
User selected their Windows PC's Docker Desktop as the deployment target.
Keep test/build on GitHub-hosted runners; use a repository-scoped Windows runner
only for main deployment. Prepare Windows rollback fault tests before implementation.
The local runtime .env stays outside runner checkouts and is never committed.

## Browser menu catalog extension, 2026-12-09
User requested a full catalog view, AI-validated custom menus, and JSON sharing.
Use the persistent browser identity cookie to scope SQLite menus and rejection caches.
Names are normalized locally before spending tokens; transport failures are not rejection decisions.
Every approved menu gets validated classification attributes for existing variety scoring.
After every five accepted additions, one additional AI request may merge duplicates, including
custom-to-built-in merges. Validate the entire merge plan before changing anything, preserve meal
records and exclusions, and retain aliases so duplicate names cannot be re-added for more tokens.
Failed/budget-limited cleanup remains pending for an explicit retry. No automatic retry loop.
Export approved custom menu names only. Imports validate the file first, then use the same add
endpoint sequentially; imported attributes never bypass AI validation. Limit to 100 custom menus.
Keep all work and TDD commits local; the user will push and merge on GitHub.

## Windows deployment image retention
After verified replacement and backup removal, retain current and previous deployed image IDs.
Persist the distinct previous ID across same-commit reruns; defer deletion when it cannot be established.
Remove only unused, project-labelled, immutable SHA tags in the deployed image repository.
Protect stopped/running container references and unrelated tags. Cleanup is best effort, never runs
on deployment failure, and does not prune build caches or volumes. Work remains local for user push/merge.

## LLM diversity score extension
User requested AI-evaluated diversity scores instead of normal recommendations always showing the
fixed baseline 50. Rule scores still preselect nine eligible candidates and provide offline fallback;
their numbers are not included in the LLM prompt. The model evaluates each selected candidate using
the target slot, menu attributes, preceding same-day meals and the preceding seven days of history.
Require an exact integer 0-100 and a bounded Korean explanation. Reject booleans, fractions,
out-of-range/missing scores and other invalid contracts; mark real fallback scores as rules.
Return validated AI scores sorted descending without overwriting them in the API. The UI labels AI
estimates separately from the rule calculation. No nutrition measurement is claimed; legitimate ties
are allowed. User explicitly authorized this scoring change and GitHub push, overriding the earlier
local-only boundary for this task.
