# ENV-CARD — malha environment card (draft until P1 gates)

| Field | Value |
|---|---|
| env_id | `malha/auditoria-v1` |
| task modes | auditoria (v1); escrituracao, retificacao (registered, P4) |
| observation | virtual FS: `ecd.txt`, `efd_contrib.txt`, `docs/` (NF-e XMLs, extrato, policy.md) |
| actions | `query_records`, `read_document`, `run_check`, `flag_finding`, `submit` |
| reward | oracle-matched findings priced in statutory BRL exposure minus FP rework + tool-cost meter |
| verifier | L1 layout / L2 invariants / L3 malha rules / L4 injection oracle — all deterministic programs |
| floors | `file_as_is`, `flag_everything`, `stratified_random`, `malha_rules`, `direct_prompt` |
| splits | signature-disjoint; test pool seed 999, signatures committed pre-scoring |
| contamination | SHA-256 signatures + MinHash Jaccard<0.8 near-dup probe + leak probe 1.0/0.0 gate |
| coverage | 26 ECD + 33 EFD-Contrib records; `agent_judgment` classes measured only via injection oracle — see COVERAGE.md |
| verdict | `NOT_VERIFIED` — pilot gate and floors table pending (P1) |
