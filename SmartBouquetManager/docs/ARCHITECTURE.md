# Architecture
Python standard library only; one process; JSON files for state.

```mermaid
flowchart TD
 UI[Browser UI static/] -->|REST v1| W[web.py: auth, CSRF, limits]
 CLI[__main__.py] --> S
 W --> S[service.py]
 S --> A[astra.py: XLSX / detail HTML]
 S --> E[enigma2.py: lamedb v4/v5]
 S --> M[matching.py]
 S --> R[rules.py: view, filters, generation]
 S --> ST[store.py: JSON state]
 S --> AP[apply.py: plan, backup, apply, rollback]
 S --> RC[receiver.py: optional OpenWebif]
 S --> AI[assistant.py: optional OpenAI]
 AP --> F[(/etc/enigma2)]
 ST --> D[(/etc/smartbouquetmanager)]
```

## Build and test
```mermaid
flowchart LR
 S[sources] --> Q[ruff, mypy, pytest, Playwright]
 S --> B[build.py] --> V[validate_ipk.py] --> A[IPK artifact]
 B --> R[OpenATV 8.0.1 rootfs, ARM32, offline opkg]
 R --> G[draft release gate]
 Q --> G
 H[hil.py over SSH, manual] -.-> G
```

## Apply transaction
```mermaid
sequenceDiagram
 participant U as User
 participant S as Service
 participant A as Applier
 U->>S: plan
 S-->>U: diff, plan id, recording state
 U->>S: apply(plan id, approval)
 S->>S: re-plan, compare id, recording guard
 S->>A: apply
 A->>A: lock, compare hashes, back up, write journal "applying"
 A->>A: atomic writes, verify
 alt failure
  A->>A: restore originals
 end
 A-->>U: backup id
 Note over A: a journal left "applying" is rolled back at next start
```

## Data
- Channel: name, kind, provider, genre, languages, countries, markets, encryption, access, `fta` (true/false/unknown), conflict flag, quality, tuning.
- Service: reference, SID/TSID/ONID/namespace, type, provider, CAIDs, tuning. References come only from lamedb.
- Match: matched / ambiguous / unmatched / reviewed. Tolerance ±2 MHz, ±5 ksym/s, equal polarization and normalized name. If no exact name exists, a trailing `HD`/`UHD` word equal to the channel quality is ignored on the receiver name.
- State files: `catalog`, `bouquets` (with revision), `mappings`, `aliases`, `overrides`, `settings`, `auth`, `usage`; `backups/<id>/`.

Only `userbouquet.sbm_*` files and their index lines are managed. No dependency on OpenWebif or MediaStudio.

## Development and test environment
Root `Makefile` for local work and CI, `Emulator/` for the OpenATV ARM32 rootfs, `.devcontainer/` and `.vscode/` for the editor. See [ADR 0008](adr/0008-local-development-environment.md).

## Bouquet planner (ADR 0012)
```mermaid
flowchart TD
  W[Wish and profile] --> C
  L[(lamedb)] --> C[Candidates: access, quality, region, exclusions]
  A[(ASTRA metadata)] --> C
  K[(Local knowledge)] --> C
  C -->|without AI| O[Era order]
  C -->|with consent: ids and names| M[OpenAI: ordered ids and reasons]
  O --> V[Validate ids, fixed positions, maximum]
  M --> V
  V --> P[Preview] -->|user adopts, then plan/apply| B[(Bouquets)]
```
