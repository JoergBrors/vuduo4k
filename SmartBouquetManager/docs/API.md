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
| GET channels | `text, status, offset, limit` | catalogue with match, source, diff |
| POST imports/xlsx[?commit=1] | raw file, max 8 MiB | preview or import with diff |
| POST imports/detail | raw HTML | updated count |
| POST mappings | `{channel_id, ref\|null}` | |
| POST overrides | `{ref, values}` (empty removes) | |
| POST bouquets | `{revision, items:[{id?,name,kind,refs}]}` | new state; 409 if stale |
| POST bouquets/generate | `{rules:[{name,kind,filter,sort}]}` | proposal, nothing saved |
| POST export | `{id}` | filename, content |
| POST plans | `{}` | id, diff, recording |
| POST apply | `{plan_id, approved:true, no_recording}` | backup, reloaded |
| POST restore | `{backup_id, approved:true, no_recording, force}` | |
| POST assistant | `{prompt, consent:true}` | rules, proposal |
| POST settings | `openai_model, openai_daily_limit, openai_max_output_tokens, openai_timeout` | |
| POST update-check | `{}` | current, latest, available |

Access filter `fta|encrypted|unknown`. Sort `name|public_first|quality|provider`. Metadata is never a statement about entitlement or reception. No OpenAPI file yet.
