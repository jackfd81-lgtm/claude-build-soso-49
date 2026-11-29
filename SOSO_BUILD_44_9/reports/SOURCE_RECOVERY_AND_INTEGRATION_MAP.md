# Source Recovery and Deduplication Map — PH6-B449-HISTORICAL-MECHANISM-INTEGRATION-001

## 1. Deduplicated Source Inventory (SHA-256)

| Source Artifact | SHA-256 (prefix) | Status | Engineering Use |
|---|---|---|---|
| `build44_9_consolidated_production.zip` (baseline) | Prior revision `PH6-B449-MASTER-INTEGRATION-002` | Verified baseline (99/99 tests) | Base production tree |
| `Alternative Mapping Study.md` | `c575f87b040ff161` | Unique | `selector-config/1.0`, `cognitive-profile/1.0`, `graph-revision/1.0`, Architecture B overlays, 9-stage validation |
| `text 2.txt` / `text.txt` | `9a3c08b061c8b32d` | Exact duplicate pair (1 processed) | Build 44.1 Cognitive Connection & Memory Architecture (TMSG, PGB-CAP, BOHM-DRC, 12-bucket 2,208-address layout) |
| `PH6_GTML_TOK_COIN_Forensic_Consolidation_Build_44_3.pdf` / `... 2.pdf` | `d8e16239dec13a65` | Exact duplicate pair (1 processed) | Extracted embedded `evidence_payloads.zip` (749 entries, CRC clean) |
| `PH6_Build44_3_Part_1.pdf` | `f030932f67875cf9` | Unique | GTML forensic audit findings (`gtml_grammar.py` `INVESTIGATE` mode and `_quote` defects) |
| `MANIFEST_txt.pdf` | `600d9e7bee848316` | Unique | Round 2 opposition handoff provenance |

## 2. Recovered Executable GTML Kernel Payloads (`evidence_payloads.zip`)

- `R0057_gtml_core.py` -> `realcog/gtml_kernel/gtml_core.py`
- `R0058_gtml_expr.py` -> `realcog/gtml_kernel/gtml_expr.py`
- `R0059_gtml_grammar.py` -> `realcog/gtml_kernel/gtml_grammar.py` (fixed `INVESTIGATE` `mode` propagation and `_quote` escaping)
- `R0060_gtml_quantity.py` -> `realcog/gtml_kernel/gtml_quantity.py`
- `R0061_gtml_type.py` -> `realcog/gtml_kernel/gtml_type.py`
- `R0017_gtml_kernel_gate.py` -> `realcog/gtml_kernel/gtml_kernel_gate.py`

## 3. Excluded Material

- Private Precision examination material (`PRECISION_SERIES_ANSWER_KEY 2.md`, `blind_packet.json`, etc.) was strictly NOT inspected or executed.
