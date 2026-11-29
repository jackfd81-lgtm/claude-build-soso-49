# Known Limitations and Scope Boundaries — Build 44.9

1. **Host-Side Integration Only**: All verification was executed on the host Linux sandbox VM. No Raspberry Pi 5 hardware execution is claimed.
2. **Offline Sandbox / Live AI Provider**: Outbound network access is unavailable in the sandbox; live external AI providers are not verified in this environment (`offline_deterministic` and `recorded_replay` modes are verified).
3. **GTML Full Language Qualification**: The recovered GTML v0.2 kernel and semantic-conservation guard are integrated and tested, but full GTML language qualification remains `HOLD` (`gtml_full_language_qualified: false`) and GTML/TOK/COIN architectural boundaries remain explicitly marked unresolved.
4. **Private Precision Examination Material**: Private Precision examination files were deliberately excluded from inspection and execution.
5. **Authority Invariant**: Advisory authority remains strictly `ZERO` across all 98 slots, 2,208 memory addresses, and 25 CLI subcommands.
