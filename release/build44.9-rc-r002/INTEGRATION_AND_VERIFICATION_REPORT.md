# Build 44.9 RC R002: Integration and Verification Report

**STATUS: PROPOSED.** Acceptance is not met (see §5). Authority: AUTH:0. Canonical activation: DISABLED. Production: WITHHELD. Physical Pi 5 qualification: NOT_RUN.

## 1. Release identity (all verified before extraction)

| Artifact | SHA-256 | Match |
|---|---|---|
| `GEMINI_BUILD_44_9_COMPLETE_RELEASE_CANDIDATE_R002.zip` | `8094d60abbd3e4bf0e66be52143812d6e902ced8eb4b85fa384c67b2a1537d16` | yes |
| `soso_build44_9-44.9.2rc2-py3-none-any.whl` | `47b3c5e39433e5fc0524d4357db6f6a79eacbaa632197cc52997ba125870ca49` | yes |
| `soso_build44_9-44.9.2rc2-src.tar.gz` | `7484a7b9009b4d1b819e91aa3ffeb11163b3f3666be8da61e4ed1eff784f61e6` | yes |
| `Install_Pi5_B449_Rc_R002_Fixed.sh` | `23dc798e04716593a18837e508503db3f4cbbc73a7e6a696dbef4c9128ca58f6` | yes |
| zip `SHA256SUMS.txt` (10 entries) | `sha256sum -c` | all OK |

BLAKE2b-256 sidecars: zip `f4fb975a0d057e8e5a8164f19fa47ec8278dd7e6d39e3e0b73933b0484f12698`, installer `75d3fb307e55cd0f171e470739967f3ebf1938dfa9877bfb9520d528abf2b845`.

Archive safety: 422 tar entries (393 regular files, 29 directories), 0 symlinks, 0 absolute paths, 0 `..` components. Zip: same checks, clean.

## 2. Repository placement

- Repository: `jackfd81-lgtm/claude-build-soso-49` (public; default branch `main` at `a9bd6b4` = Build 44.1.0).
- Branch: `release/build44.9-rc-r002`, created from `origin/main`. It did not exist locally or on the remote. It has no upstream, so nothing can be pushed to `main` by accident.
- `SOSO_BUILD_44_9/`: the source tarball extracted unmodified, with `--strip-components=1`. Its 392-entry `MANIFEST_SHA256SUMS.txt` verifies with 0 errors.
- `SUIT_AND_BRAINS_44/` (Build 44.1.0) is untouched.
- Preserved and not touched: remote branches `build-030-import`, `build-030-1-import` and `build-44-1-update`. Also the local-only, unpushed branches `dev/44.1-participation` (`b4b7958`) and `exp/44.1-opposition-1` (`74fc037`) in `validation_runs/soso49_repair_wt`.
- Lineage: 44.9 is not a descendant of the 44.1.x dev line. Against the dev tree it differs in 26 files, adds 111 and lacks 44. It is therefore imported side by side, not merged over 44.1.

## 3. Source vs wheel provenance

- Wheel vs source: all 199 non-dist-info wheel files are byte-identical to the source archive.
- Installed modules come from isolated site-packages. `dual_coin_fabric.py` `a3031a40…86b3a` and `historical_coin_iou_compat.py` `6aba7597…db8b6` match the supplier's record.
- `version`: `PH6-B449-RC-R002` / `44.9.2rc2` / AUTHORITY=0 / 98 slots / 2,208 addresses.
- No source modifications were made by Claude.

## 4. Test batches (host: aarch64, Python 3.13.5, Debian, offline wheel install)

The host is the Pi 5 developer workstation. These are **desktop-style software test runs, not a hardware qualification**. Pi 5 status stays NOT_RUN. The installer was not executed.

| # | Batch | Command (cwd) | Exit | Result |
|---|---|---|---|---|
| A | Supplier "active" suites (8 modules) | `venv/bin/python -E -s -m unittest -v <8 modules>` (run dir: tests/fixtures/scripts only) | 0 | **44/44 PASS** |
| B | verify_build44_9 suite list (38 modules), installed wheel | same, run dir with `schemas/` added as data | 1 | **335/337 PASS**. The 2 errors are `test_system_handshake_012`, which calls `soso_app.py` by relative path and cannot run outside the source tree; the supplier excluded these 2 as well. |
| B′ | Handshake through the installed wheel | `python -m soso_app --mode cli --handshake` | 0 | ALL_UNITS_COHERENT, 12/12 mandatory, 2/2 optional |
| C | `verify_build44_9.py` in-tree | (source tree) | 0 | manifest 392/0 errors, demo PASS, smoke PASS, **337/337 PASS** |
| D | R01D replacement fixture replay | `scripts/run_r01d_replacement_replay.py --execution-mode {direct_runtime,governed_suit}` | 0 / 0 | 10/10 semantic pass in each mode; fixture and answer-key hashes unchanged before and after |
| E | Default activation | installed wheel | n/a | `coin_enabled` default False; Higher fabric unconfigured by default; `b3_scheduler.recommend(enabled=False)` |
| F | Wheel rebuild (setuptools 80.9.0, `SOURCE_DATE_EPOCH=1795824000`, umask 022), twice | `pip wheel --no-build-isolation --no-index` | 0 | Two rebuilds identical to each other (`a2b3c140…c5bcb0`). **Not byte-identical to the frozen wheel**: content is identical, but zip entry order differs (build-filesystem order) and the mode of `deploy/pi5_arm64/install_and_accept_pi5.sh` differs (0644 in tarball, 0755 in wheel). |
| G | Full discovery, all 134 test files, in-tree | `python -m unittest discover -s tests -t .` | 1 | 661 run, 8 failures, 76 errors (classified below) |
| H | `tests.test_build43` on the **44.1.0 baseline** (`a9bd6b4`) | in-tree | 0 | **26/26 PASS** |
| H′ | `tests.test_build43` on the installed 44.9 wheel | run dir | 1 | **20/26: 6 FAIL** |

The batches overlap: A ⊂ supplier's 44, B ≈ C, and G is a superset. **Do not sum them.** Unique-test reproduction of the supplier's claim: 44 + 335 = 379 of 381 on the installed wheel, plus the 2 handshakes in-tree (C). The supplier's 381/381 is reproduced on this host only in that split form.

Batch G classification:
- 55 import errors: 34 need `pytest`, which is not installed in the offline venv; 21 import modules that are not in this release (`adapters`, `eval009`, `eval011`, `eval014`, `eval022`, `deploy.orangepi`, `brain49_path_explain`, `test_build43` as a top-level module). These test files are inherited and the release does not ship what they import.
- 16 errors in `test_dual_coin_fabric_cf01_cf16`: `dual_coin_fabric` has no attribute `run_coin_comparative_case`. The manifest declares this file superseded (R001, historical only).
- Server/CLI tests (`test_unified_realcog_008`, `test_unified_application_013`, `test_test020`): `realcog_cli.py` has no `serve` subcommand, so the HTTP server cannot start.
- **Real behavioural failures:** 6 in `test_build43` (Lower-only, Higher-only, joined Lower-first, independent follow-up) and 1 in `test_stage_a_negative_controls` (`neg6`: expected ABSTAIN, got SUPPORTED).

## 5. Acceptance verdict (PROPOSED)

Not met, on the criterion "No new regression":

1. **REGRESSION: `test_build43` mode isolation.** 26/26 pass on 44.1.0 and 20/26 fail-6 on 44.9. The only test-file change is an added `event` timestamp on `TOX_EARLY`. Failures:
   - `higher_only_never_invokes_lower`: UNRESOLVED, expected COMPLETED.
   - `lower_only_never_invokes_higher`: unexpected set membership.
   - `crossing_consumed_and_higher_changes_with_lower`: ABSTAIN, expected SUPPORTED.
   - `higher_only_unresolved_records_the_missing_discriminator`, `higher_only_follow_up_stays_terminal`, `join_against_independent_case_fails_mode_mismatch`.

   This directly touches Prompt 3 item 8 (Lower-first / Higher-first / Lower-only / Higher-only). The supplier's 381 selection excluded `test_build43`.
2. `neg6_same_event_different_subjects_no_conflict` fails. This is a negative control: it returns a false SUPPORTED.
3. The strict 24-case result (COIN OFF 12/24, COIN ON 24/24) is **not reproducible from the release**. No 24-case fixture, answer key or COIN-toggle runner is shipped. The only replay fixture has 10 cases and no COIN switch. It remains supplier-recorded evidence only.
4. The frozen wheel is content-identical to the source but not byte-reproducible from the shipped tarball.
5. Documentation defects:
   - `PI5_RUNBOOK_RC_R002.md` step 3 documents the old 3-argument call (`zip <sha>`). The fixed installer takes `zip [INSTALL_BASE]`, so following the runbook would install under a directory named after the hash.
   - The installer bundled inside the zip (`deploy/install_pi5_b449_rc_r002.sh`, `0288c92b…`) is the unfixed version. Its wheel-hash check is skipped when the default is used.
6. The root `schemas/` directory is not packaged in the wheel, so 7 schema subtests need the source tree.
7. Physical Pi 5: NOT_RUN. The 98 registered slots are not 98 demonstrated cognitive handlers; the handshake reports 16 registered cognitive functions.

{"proposed_by":"claude-code-lane2","proposed_at_utc":"2026-11-29T01:20:23Z","api_call_log_ref":"session_01XJCWKbETdCSb87ysn3Abax","ratified_by":null}
