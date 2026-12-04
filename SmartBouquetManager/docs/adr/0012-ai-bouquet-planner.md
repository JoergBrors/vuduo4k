# ADR 0012: AI orders candidates, local code decides

Status: accepted, 2026-12-04. Supersedes ADR 0006 (AI creates filter rules). The OpenAI model has not been called live.

## Problem
The model could only produce AND-combined filters, and unknown metadata never satisfies a filter. On one real lamedb `markets` was empty for all 307 TV services, so "public + market Germany" returned nothing, while "public" alone returned 42. The rule the user actually received was not recorded.

## Decision
1. Locally build one candidate per programme: access check (HD+/pay-TV as declared by the user), quality choice, regional variant, exclusions.
2. One structured Responses API call receives the wish, the profile and up to 450 candidates (internal id, name, quality, genre, public, access) and returns ordered ids with reasons.
3. Locally drop unknown and repeated ids, then enforce kept positions, fixed positions and the maximum. The model order is never re-sorted.
4. Without AI the same rules run on the local era profiles. Empty results carry diagnostics.

One call instead of separate intent, planning and explanation calls: fewer costs and requests. Service references, frequencies and receiver data stay local.

## Revision (same day): compact data and complete grouping
The channel list is sent as a `|`-separated table with legends for repeated texts; the model answers with numbers and one reason per bouquet instead of one per channel. With `group_all` (default) every service not placed by the plan is grouped locally (themes, variants, encrypted, radio); only the user's explicit exclusions stay out. Radio and variants are not sent to the model.

## Consequences
- Channel names of the receiver now leave the house when the user ticks the consent box (before: only vocabulary).
- With AI, hard limits (scope, access, exclusions, fixed positions) come from the form; the free text only steers selection and order among candidates.
- The access check relies on lamedb CA ids and the user's statement; it is no proof of entitlement.
- JSON filter rules stay and now report which criterion emptied a result.
