# Remaining Genuine Blockers (Class 1 / Class 2 / Class 3)

## Class 1 (Blocks Dependent Release Gate Only)
- **Physical Raspberry Pi 5 ARM64 execution & thermal/power-loss testing**: Requires physical Pi 5 hardware (acceptance bundle ready in `deploy/pi5_arm64/`).
- **Live external AI provider qualification**: Outbound network is disabled in the host sandbox (`offline_deterministic` and `recorded_replay` verified).

## Class 2 (Required Later; Does Not Block Host Repairs)
- **Legacy pytest/historical-module test population (63 items in broad discovery)**: 34 tests require `pytest` (not installed in stdlib-only VM), 20 import removed pre-44.9 modules (`adapters`, `soso_app`, `deploy`, `eval009/011/014/022`, `brain49_path_explain`), and 9 invoke removed top-level CLI scripts (`soso_app.py`, `realcog_cli.py`, `selection_work/test020.py`). All 7 missing Build 42 schema errors were repaired (`test_build42_next` now 42/42 PASS).
- **GTML Full Language Qualification**: Remains `HOLD` with unresolved GTML/TOK/COIN boundaries.

## Class 3 (Optional / Deferred)
- Production GUI, remote authentication, and authoritative PH6 instrument write integration (explicitly out of scope for standalone AUTH:0 runtime).
