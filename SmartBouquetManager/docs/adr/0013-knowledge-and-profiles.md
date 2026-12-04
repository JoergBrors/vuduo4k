# ADR 0013: local knowledge base and user profile

Status: accepted, 2026-12-04.

- `sbm/knowledge.py` (versioned) holds regions and third programmes, channel families, former names, era orders and themes. A Python module needs no extra packaging.
- **The entries are editorial recommendations from general knowledge. No sources or validity periods are recorded and nothing was verified.** They need review before being presented as history.
- One profile is stored in `<data>/profile.json` and prefills the form. No viewing habits are analysed and nothing is learned from edits yet.
