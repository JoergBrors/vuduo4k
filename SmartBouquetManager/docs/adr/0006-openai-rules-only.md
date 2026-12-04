# ADR 0006 – The assistant produces rules, not channel lists
Status: accepted.
Responses API with strict JSON schema, `store: false`, via urllib (no SDK). The model gets the instruction and metadata vocabulary, returns filters and sort keys, which are validated and evaluated locally; it cannot invent references. No default model: the user chooses it. Limits: requests per day, output tokens, timeout. These bound but do not measure cost.

Superseded by ADR 0012.
