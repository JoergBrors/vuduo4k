# Architecture
## Current
app.py: lamedb-v4 reader, local HTTP UI, POST /export, validates reference membership, exports text only.
astra.py: bounded XLSX ZIP/XML import, aliases, catalogue filter, transponder matching, CLI JSON or bouquet. Current matching exact normalized name plus frequency (±2 MHz), polarization, symbol rate (±5 ksym/s); one candidate required. Current parser assumes first worksheet and v4 layout. Synthetic fixtures only.
## Target
```mermaid
flowchart TD
 A[ASTRA manual XLSX / permitted fetch] --> C[Normalized catalogue]
 B[Enigma2 lamedb v4/v5] --> M[Matching engine]
 C --> M
 M --> D[Local SQLite catalogue and provenance]
 D --> E[Filter and bouquet editor]
 E <--> K[Optional OpenAI rules]
 E --> P[Preview and diff]
 P --> X[Explicit approval]
 X --> T[Backup / transaction / reload / verify]
 T --> R[Enigma2 bouquets]
 T --> U[Rollback]
 E --> API[Versioned REST API]
```
Proposed modules sources, enigma2, matching, bouquets, storage, intelligence, web. Separate pure functions from IO. Keep runtime small, avoid compulsory cloud services.
## Data model (proposed)
SourceSnapshot: source URI, import time UTC, SHA256, schema revision. Channel: source ID, name, aliases, origin countries, markets, languages, genre, quality, access, encryption, provider; missing fields unknown. Tuning: orbital position tenths degrees east, frequency kHz, polarization, symbol rate symbols/s, optional SID/TSID/ONID. LocalService: raw validated reference, IDs, name, tuning. Match: candidate references, evidence, status matched/ambiguous/unmatched/reviewed. Bouquet: stable local ID, title, ordered references. ChangePlan: input revision/hash, diff, approval, backup ID, state. Store provenance per field; metadata is not evidence of live reception.
## Boundaries
Independent loopback HTTP, no OpenWebif dependency for catalogue preview; reload via supported Enigma2 mechanism only after validation. No remote shell endpoint. Future API client MediaStudio uses versioned interface. Actual init integration, package dependencies and lamedb v5 remain unverified.
