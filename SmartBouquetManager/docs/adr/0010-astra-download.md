# ADR 0010: Opt-in automatic download of the ASTRA channel list
Status: accepted on the owner's request, 2026-12-04. Replaces the "no network fetch" decision of ADR 0002.

## Findings (analysed 2026-12-04 with Playwright, one page visit)
- "XLSX Herunterladen" requests `GET https://astra.de/channel-finder/listing` plus the page's query string (observed `?layout=list`) and builds the XLSX in the browser (SheetJS, `XLSX.writeFile`). **There is no server side XLSX.**
- No cookies, no special headers needed; plain `GET` answers `application/json`. No `ETag` or `Last-Modified`.
- The response holds all entries (1567 observed), not one result page. Page filters work as query parameters (checked: `filter[service_type]=radio` gave 187 radio entries); other filters not verified.
- The XLSX has 14 columns taken from this JSON. The JSON additionally has countries and packages.
- `robots.txt` does not disallow the page or this path.

## Terms of use
https://astra.de/nutzungsbedingungen-1 permits private use only and forbids reproduction, further processing and distribution, and deep links from websites. It says nothing about automated retrieval. The imprint forbids commercial copying and distribution. **This is not a legal assessment; whether automated retrieval is allowed is unclear.**

## Decision
- Download the JSON (standard library) and feed the existing importer; do not generate an XLSX.
- Off by default. Enabling needs an explicit confirmation of private use. Intervals: off, daily, weekly, monthly; at most three attempts per run; identifying User-Agent; HTTPS and astra.de only, also after redirects.
- Originals stay on the device (`astra-archive/`, mode 600, last 10) with SHA256 and provenance. No data in the repository, in packages or CI artifacts.
- Failures, non-JSON answers and lists shrunk to less than half keep the previous catalogue.
- Manual XLSX/JSON import remains.
- Filtered requests are not used: the full list keeps comparisons stable.

## Consequences
The endpoint is undocumented and can change or be blocked at any time. `make astra-live-test` (one request, never in CI) detects that. If SES objects, set the interval to off or remove `sbm/astra_source.py`.
