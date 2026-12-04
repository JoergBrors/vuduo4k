# ADR 0004 – JSON state and journaled file transactions
Status: accepted.
JSON files with atomic replace instead of SQLite: a few thousand records, no extra OpenATV package. Revisit if receiver measurements show a problem.
Bouquet writes are not atomic across files, so each apply keeps a backup and journal; failures roll back immediately, interrupted runs at next start. Only `userbouquet.sbm_*` is managed.
