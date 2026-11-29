# Build 44.9 RC R003: Release Notes

**STATUS: PROPOSED.** Release candidate only. AUTH:0. Canonical activation: DISABLED. Production: WITHHELD. Physical Pi 5 qualification: NOT_RUN.
Not production-ready. Not deployed to hardware. Not merged.

## 1. Identity

| Item | Value |
|---|---|
| Release | `PH6-B449-RC-R003`, wheel `44.9.2rc3`, manifest `PH6-B449-RC-R003-MANIFEST-V1` |
| Supersedes | `PH6-B449-RC-R002` (`44.9.2rc2`). R002 remains frozen and unmodified under `release/build44.9-rc-r002/` and at commit `3f196b0` |
| Source | branch `release/build44.9-rc-r003`, release commit `74c8212300d1` (tree `SOSO_BUILD_44_9/`) |
| Corrective engineer | Claude (Anthropic, `claude-opus-5-5`), on Gemini's R002 |

| Artifact | SHA-256 |
|---|---|
| `SOSO_BUILD_44_9_RC_R003.zip` (bundle) | `d1c199c4d4649abfce9632a0dbb7377c7d2f00d69f5f1b9b3b0023498bed0e6b` |
| `Install_Pi5_B449_Rc_R003.sh` (standalone, pinned) | `9a6875ab4e01af6cbdea11c59748967fa558a05f8bc3dffc1018319fe590cdb1` |
| `soso_build44_9-44.9.2rc3-py3-none-any.whl` | `69a3cbadefe9e604adcb164382e518483df30987c356fa00e438a897eeaf5f79` |
| `soso_build44_9-44.9.2rc3-src.tar.gz` | `33577b3062a752948b29bcd293dac58f47a805199e564bef80006216c50ec07d` |

Full lists: `SHA256SUMS_RELEASE.txt` and `BLAKE2B256SUMS_RELEASE.txt` (this directory), plus `SHA256SUMS.txt` inside the bundle.

## 2. Defects fixed

Each defect was first reproduced by a test in `tests/test_r003_corrective.py` (commit `034f25f`). That run had 16 non-passes: 15 failures and 1 error, raw log `evidence/05_…`. The fixes followed in commit `cd32f3a`.

| ID | R002 defect | Root cause | Fix (minimum) |
|---|---|---|---|
| D1 | `higher_only` ended UNRESOLVED/ABSTAIN for a valid H2 answer | `_mode_higher_only` never put the `hypotheses`/`observed` it received into `case["inputs"]`. The L42 gate then reported `higher_only_missing_hypotheses_or_observed` | record them, as the joined modes do. Empty arguments do not erase `start_case` inputs |
| D2 | `lower_only` invoked HIGHER (U42); `higher_only` invoked LOWER (L01, L42) | 44.9 added L01 goal binding and L42/U42 closing review to every mode, without regard to the independent-mode contract | in an independent mode, a cross-tier L01/L42/U42 call **still runs, still gates and is still journalled**. It is listed in `governance_checkpoints` (`direct_checkpoint_call`, the existing U36–U41 pattern) instead of as an invocation of the other tier. This also holds after restart: the rebuild is matched by `output_ref` |
| D3 | `joined_lower_first` coherent case ended ABSTAIN (`unbound_goal:unsupported`) | L01 marked a descriptive `general_evaluation` goal UNSUPPORTED even when explicit hypotheses defined the question | bound when `has_hypotheses`, which is the signal L01 already used against AMBIGUOUS. Without hypotheses the goal stays UNSUPPORTED (control test) |
| D4 | negative control `neg6` returned SUPPORTED `{'ambient_temp': '21.0', 'thermal_delta_c': '4.2'}` | the new `multi_entity_evaluation` branch merged an unrelated same-event reading into an answer to a hypothesis case | disabled for hypothesis cases. This restores 44.1.0's ABSTAIN "multiple candidate conclusions". Open evaluations keep `multi_entity_evaluation` (control test D08D) |

Controls in the same file show that no gate was bypassed:
- U42 rejection still blocks `lower_only`.
- `higher_only` without an observation still does not complete.
- Joined modes still record L01/L42/U42 as native invocations.

**One existing-test edit, which needs ratification:** `test_build43::test_lower_only_never_invokes_higher`. Its exact slot list now includes the same-tier L01 and L42 that 44.9 added, and it now asserts the U42 checkpoint. The tier-isolation assertions are unchanged. No other assertion was changed or weakened. No factual outcome was changed to make a test pass. neg6 now gives the 44.1.0 outcome on identical inputs.

**Unchanged:** Dual COIN Fabric, the eight relationship types, historical CHECK → IOU → LINE, multi-IOU attribution, Suit, CRAM-PU, memory architecture. No new engine. The runtime diff is +57/−7 lines in 3 files; see `SOURCE_DIFF_R002_TO_R003.patch`.

## 3. Packaging, installer, runbook

- **R002 reproducibility, explained and proven.** `scripts/build_reproducible_wheel.py --record-mode 0o664` rebuilds the frozen R002 wheel `47b3c5e3…ca49` **byte-for-byte** from the frozen R002 source archive. This identifies both differences:
  1. ZIP entry order: R002 used sorted order, while a stock bdist_wheel uses walk order.
  2. Modes: `install_and_accept_pi5.sh` is 0755 in the wheel but 0644 in the archive, and `RECORD` is 0664 because of umask 002.

  No frozen artifact was touched.
- **R003 packaging:**
  - Sorted entries and a fixed timestamp (2026-11-29T00:00Z).
  - `.sh` 0755 in the git tree, the tarball and the wheel. Everything else is 0644, including `RECORD`.
  - The wheel built twice from git is identical, and the wheel built from the R003 tarball is identical to both.
  - The tarball built twice is identical, and so is the bundle with its installer.
  - All 199 payload files are byte-identical to the source, and all 204 RECORD hashes are valid.
- **Installers:**
  - The standalone installer pins both the bundle and the wheel hash. Its arguments are `[ZIP] [INSTALL_BASE]`. It rejects a hash given as the second argument, which is the R002 runbook mistake.
  - The in-package installer requires the bundle hash, with no default, environment override or skip. It then checks the wheel against the bundle's `SHA256SUMS.txt`.
  - Both installers reject unsafe archive paths and never delete or overwrite an existing installation.
- **Runbook:** `PI5_RUNBOOK_RC_R003.md` now documents the actual arguments of both installers.

## 4. Validation (host: Pi 5 development workstation, aarch64, Python 3.13.5; software runs, not hardware qualification)

| Run | Result | Evidence |
|---|---|---|
| Build 43 four-mode suite (26) | **26/26** in-tree and installed (R002: 20/26; 44.1.0: 26/26) | `10_…`, `iw_12_…`, `06_…` |
| Stage A negative controls (9) | **9/9** in-tree; 8/9 installed: `test_loaded_from_patched_stage_a_tree` asserts an in-tree import by design | `10_…`, `iw_12_…` |
| R003 regression tests (14) | **14/14** (on R002: 16 non-passes across the 3 suites) | `05_…`, `10_…` |
| `verify_build44_9.py` in-tree | **386/386 PASS**, manifest 396 files / 0 errors, demo PASS, ProductionRuntime smoke PASS (revision R003) | `10_…` |
| Verifier suite from installed wheel | 383/386. The 3 failures need the source tree: 2 `test_system_handshake_012` (excluded by R002 as well) and the Stage A tree test | `iw_11_…` |
| Native COIN / historical IOU / SIGKILL / closing gates (supplier "active" 8 modules) | **44/44** from installed wheel | `iw_10_…` |
| Four-mode end-to-end, authorization, restart, defaults (installed wheel) | **11/11** | `iw_20_…json` |
| R01D replacement replay (10 cases) | **10/10** `direct_runtime` and **10/10** `governed_suit`; fixture and answer-key hashes unchanged | `iw_21_…` |
| Import provenance | all 10 probed modules from `site-packages`; identity R003; AUTHORITY 0 | `iw_02_…` |
| Installer exercise (scratch `INSTALL_BASE` on this host) | 2 installs OK + 9 fail-closed cases with the documented exit codes | `installer_exercise/` |

The 11 end-to-end checks:
- `lower_only` completes with CONFLICT, uses LOWER only, and has a U42 checkpoint.
- `higher_only` completes SUPPORTED H2, uses HIGHER only, and has L01/L42 checkpoints.
- `joined_lower_first` gives SUPPORTED for the coherent case and CONFLICT for the conflicting one. The crossing is CONSUMED in both.
- `joined_higher_first` goes HOLD → RELEASED → COMPLETED.
- After restart, the invocations, tiers and checkpoints are identical.
- An invalid principal is denied (`AuthorizationError`).
- An ungranted agent cannot complete a case.
- COIN is unconfigured and disabled by default.
- `b3_scheduler.recommend` defaults to `enabled=False`.
- `configure_coin_fabric` requires an explicit `coin_enabled`.

**Exact IOU attribution and restart** are covered by the 44 active tests. These include `test_dual_coin_historical_qual_r002`:
- 01: concurrent IOUs do not auto-satisfy each other.
- 02: reordered responses bind the exact IOU digest and LINE.
- 04: a duplicate digest cannot satisfy a second IOU.
- 09: crash between transport release and semantic commit.

They also include the OS-level SIGKILL restart test.

### Test-by-test comparison (full `unittest` discovery over `tests/`)

| Build | Ran | Pass | Fail | Error |
|---|---|---|---|---|
| 44.1.0 | 286 | 246 | 2 | 39 |
| RC R002 | 645 | 582 | 8 | 56 |
| **RC R003** | 659 | **603** | **1** | **56** |

R002 → R003:
- 7 fail → pass: the 6 `test_build43` tests plus neg6.
- 14 new tests, all pass.
- **0 regressions.**
- 0 tests that pass on 44.1.0 fail on R003.

The 57 remaining non-passes are identical to R002's:
- 35 import errors: modules or test helpers not shipped in the release, such as `adapters`, `eval009`, `pytest`.
- 16 errors in `test_dual_coin_fabric_cf01_cf16`: it calls the R001 API, which the supplier's own manifest declares "superseded … historical traceability only".
- 6 CLI/HTTP `serve` tests: `realcog_cli.py` has no `serve` subcommand.

Per-test table: `evidence/30_test_by_test_441_r002_r003.csv`.

### Supplier 381-test baseline

The 381 tests are the 44 active tests plus R002's 337 verifier tests.
- On R003's installed wheel: 44/44 and 335/337. The other 2 are the `test_system_handshake_012` relative-path subprocess tests, which pass in-tree (386/386).
- So 381/381 is reproduced in split form, the same as R002.
- The supplier ran on x86_64 with Python 3.11; this run is aarch64 with Python 3.13.5.

## 5. Not reproduced (no inputs; nothing manufactured)

- **24-case COIN OFF/ON** ("12/24 COIN OFF | 24/24 COIN ON", recorded only in `RELEASE_MANIFEST_RC_R002.json`).
  - R002 ships no 24-case fixture, answer key or COIN-toggle runner, and none was found on this host.
  - The only replay fixture has 10 cases and no COIN switch.
  - This remains supplier-recorded evidence. No answer key was created and no reproduction is claimed.
- `test_dual_coin_fabric_cf01_cf16` (16): it targets R001 APIs (`run_coin_comparative_case`, `CoinFabricStateStore`, `state_db_path=`) that the supplier superseded. They were not reimplemented, since the instructions said not to add duplicate engines.

## 6. Remaining limitations

1. Physical Pi 5 qualification is **NOT_RUN**. The installer exercise above was a scratch-directory test on the development host, not a deployment.
2. The `test_build43` slot-list edit (§2) and the D2 checkpoint representation are design decisions that need operator ratification.
3. D4 restores 44.1.0's conservative ABSTAIN. Answering H2 from the in-scope reading alone would need scope-aware filtering in L31. That is a behaviour expansion and was not attempted.
4. The root `schemas/` directory is still not packaged in the wheel. 7 schema subtests need the source tree.
5. The 98 registered slots are not 98 demonstrated cognitive handlers.
6. Naming: R002's internal `test_gemini_build44_9_r003_stage_*` files and `PH6-B449-CORRECTIVE-R003C` headers are Gemini's corrective stages inside R002. They are not this release candidate.
7. The build venv used setuptools 80.9.0, downloaded from PyPI into a scratch venv (sha256 `3d209672…07e4`). Nothing was installed system-wide.

## 7. Provenance

An earlier, interrupted session (`session_01XJCWKbETdCSb87ysn3Abax`) left uncommitted partial R003 edits. They are preserved verbatim as `evidence/90_prior_session_partial_r003_uncommitted.patch`. Its D1/D2 approach was adopted, with two changes:
- the event journal is no longer skipped for checkpoint calls;
- restart rebuild applies the same classification.

{"proposed_by":"claude-code-lane2","proposed_at_utc":"2026-11-29T05:20:00Z","api_call_log_ref":"session_01XJCWKXooUQyvLwgCoRgjkA","ratified_by":null}
