# REST API v1
JSON over HTTP. Errors: `{code, message, request_id}` with 400, 401, 403 (origin/CSRF), 404, 409 (conflict), 411, 413, 415, 421 (Host), 429, 503.

Every POST needs `X-CSRF-Token` from `GET /api/v1/session` (or from login). With a password configured, everything except `health`, `session`, static files and `login` needs the session cookie. JSON bodies use `Content-Type: application/json`.

| Method and path | Body / query | Result |
|---|---|---|
| GET health | | status, version |
| GET session | | authenticated, csrf, password |
| POST login / logout | `{password}` | csrf and cookie |
| GET status, diagnostics, settings, bouquets, backups | | |
| GET services | `text, kind, access, qualities, countries, markets, languages, genres, providers, categories, exclude_categories, tags, public, hdplus, sort, offset, limit` | total, items, options, duplicates |
| GET channels | `text, status, quality, access, offset, limit` (`access=fta\|encrypted`; unknown values always shown) | catalogue with match and `transponder_known`, uhd summary, source, diff |
| GET astra | | consent, interval, running, next_due, state, source, terms |
| POST astra/refresh | `{}` (needs `astra_consent`) | result `updated`\|`unchanged`, channels, sha256, diff; 409 if running |
| POST openai-key | `{key}` (empty deletes); loopback or TLS only | settings, never the key |
| POST openai-models | `{}` | items (model ids reported by OpenAI) |
| GET templates | | template names, federal states |
| POST bouquets/template | `{template: bundesland\|public\|hdplus\|sd, state}` | proposal, nothing saved |
| POST scan/takeover | `{services: [[sid, tsid, onid]], approved, no_recording}` | `{requested, backup}`; GET scan reports `takeover` |
| GET snapshots / POST snapshots | `{}` | full backups of lamedb and bouquet files |
| POST snapshots/restore | `{id, approved:true, no_recording}` | restored, previous, reloaded |
| POST imports/xlsx[?commit=1] | raw file, max 8 MiB | preview or import with diff |
| POST imports/detail | raw HTML | updated count |
| POST mappings | `{channel_id, ref\|null}` | |
| POST overrides | `{ref, values}` (empty removes) | |
| POST bouquets | `{revision, items:[{id?,name,kind,refs}]}` | new state; 409 if stale |
| POST bouquets/generate | `{rules:[{name,kind,filter,sort}]}` | proposal, nothing saved; empty entries carry `diagnosis` |
| POST export | `{id}` | filename, content |
| POST plans | `{}` | id, diff, recording |
| POST apply | `{plan_id, approved:true, no_recording}` | backup, reloaded |
| POST restore | `{backup_id, approved:true, no_recording, force}` | |
| GET profile | | stored planner profile |
| GET receiver-bouquets | | existing bouquets of the receiver (read only): name, kind, refs, skipped |
| POST bouquets/sort | `{refs, profile}` | refs in habitual order, nothing saved |
| POST planner | `{profile, ai:false\|true, consent}` | source, bouquets (name, refs, items with reason), missing, not_found, blocked, diagnostics; with AI: notes, model, tokens, rejected_ids, placed_by_model; diagnostics.unassigned/excluded; profile `group_all` (default true) |
| POST settings | `openai_model, openai_daily_limit, openai_max_output_tokens, openai_timeout, astra_consent, astra_interval, scan_auto, scan_last_tuner` | |
| GET scan | | plugin (alive), state, reason, total, remaining, current, slot, signal, tuners, failed, log, results (`neu\|geändert\|bekannt`), command, auto |
| GET scan/targets | | transponders from satellites.xml with reason and missing channels |
| POST scan/start | `{mode: missing\|all\|selected, transponders:[keys]}` | queued |
| POST scan/command | `{command: pause\|resume\|abort}` | command; 400 without a job |
| POST update-check | `{}` | current, latest, available |

Access filter `fta|encrypted|unknown`. Sort `name|public_first|quality|provider`. Metadata is never a statement about entitlement or reception. No OpenAPI file yet.
