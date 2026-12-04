# Requirements and acceptance criteria
P0: inspect existing repository, real XLSX and sanitized receiver lamedb v4/v5; document schema, rejected records, units, satellite position, unknown access. Import reproduces known examples including ProSiebenSat.1 UHD as encrypted (verify current source), never classifies unknown as FTA.
P1: deterministic matching including reviewed aliases, SID where available, duplicate handling, no guessed refs. Test mismatches, repeated names, transponder changes, missing IDs. D/A/CH origin, language, market separate. Separate FTA HD/UHD and HD+ bouquets; provider membership is not entitlement.
P2: browser upload, validation summary, search/filter, select multiple, drag/drop plus keyboard ordering, custom grouping, preview and download. German UI, accessible mobile layout, no changes during preview.
P3: secure apply/reload/restore with backup, optimistic revision check, atomic changes, rollback and recording guard. Test unrelated bouquet preservation and failure recovery.
P4: optional OpenAI assistant converts user request into validated selection rules. Deterministic fallback and explicit consent. No secrets or card data transmitted.
P5: service lifecycle and installable IPK, checksum, release gate, documented manual updates, uninstall preserves personal data. Hardware test original duo4k OpenATV 8.0.1. Test boot/restart, low storage, recording coexistence, rollback and actual free/authorized HD/UHD tuning. No artificial claims about supported formats.
P6: authenticated versioned API for MediaStudio. Optional permitted scheduled ASTRA refresh shows additions/removals before apply. No automatic overwrites.
All stages: maintain ADRs, status, tests, privacy, reproducible build instructions and documented limitations.
