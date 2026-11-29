AI Identity: Claude | Provider: Anthropic | Model: claude-opus-5-5
Assigned Role: Corrective implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
Build: PH6-B449-RC-R003 | Date: 2026-11-29 | Document Type: Source change record | Authority: ZERO

# Build 44.9 RC R003 — changes from RC R002

`PH6-B449-RC-R003`, wheel `44.9.2rc3`, manifest `PH6-B449-RC-R003-MANIFEST-V1`.
AUTH:0. Canonical activation DISABLED. Production WITHHELD. Physical Pi 5 NOT_RUN.

Note: R002's own test files named `test_gemini_build44_9_r003_stage_{a,b,c}` and the
`PH6-B449-CORRECTIVE-R003C` header refer to Gemini's internal corrective stages inside R002.
They are not this release candidate (`RC-R003`).

## Behaviour fixes (each reproduced by `tests/test_r003_corrective.py` before the change)

| ID | Defect in R002 | Fix | File |
|---|---|---|---|
| D1 | `higher_only` never recorded the `hypotheses`/`observed` it was given, so the L42 closing gate blocked every valid answer (`higher_only_missing_hypotheses_or_observed`) | record them in `case["inputs"]` as the joined modes do; empty arguments do not erase `start_case` inputs | `build040_runtime/investigation.py` |
| D2 | 44.9 added L01 and L42/U42 to every mode; in `lower_only`/`higher_only` this crossed tiers (Build 43 contract; 26/26 on 44.1.0) | in an independent mode a cross-tier L01/L42/U42 call still executes, still gates and is still journalled; it is listed in `case["governance_checkpoints"]` (`direct_checkpoint_call`, the U36–U41 pattern), live and after restart rebuild | `build040_runtime/investigation.py` |
| D3 | L01 marked a descriptive `general_evaluation` goal UNSUPPORTED even when the case supplied candidate hypotheses, so the joined case ABSTAINed | such a goal is `FULLY_BOUND` when `has_hypotheses`; without hypotheses it stays UNSUPPORTED | `contract/historical_cognitive_ops.py` |
| D4 | negative control `neg6`: a hypothesis case got a compound `multi_entity_evaluation` SUPPORTED answer that merged an unrelated same-event reading | no compound answer when `has_hypotheses`; falls through to the 44.1.0 ABSTAIN "multiple candidate conclusions"; open evaluations unchanged | `contract/functions025.py` |

Existing-test edit (one): `tests/test_build43.py::test_lower_only_never_invokes_higher` — the exact
slot list now includes the same-tier L01/L42 added in 44.9 and asserts the U42 checkpoint.
Tier-isolation assertions are unchanged. Requires operator ratification.

`verify_build44_9.py` now also gates `tests.test_build43`, `tests.test_stage_a_negative_controls`
and `tests.test_r003_corrective`.

## Packaging and installer

- `scripts/build_reproducible_wheel.py`: sorted entries, one fixed timestamp, explicit modes,
  fixed umask, offline. With `--record-mode 0o664` it reproduces the frozen R002 wheel
  `47b3c5e3…ca49` byte-for-byte from the R002 source archive, which identifies both R002
  differences: entry order, and modes (`.sh` 0755 in the wheel but 0644 in the archive; RECORD 0664 from umask 002).
- `deploy/pi5_arm64/install_and_accept_pi5.sh` is 0755 in the source tree and the wheel.
- `scripts/write_manifest_sha256.py` writes the manifest in the R002 format (reproduces R002's byte-for-byte).
- In-package installer: the bundle SHA-256 is a mandatory argument (R002 made it optional and skipped the wheel check by default).
- Runbook rewritten to match the delivered installers' actual arguments.

## Not changed

Dual COIN Fabric, the eight relationship types, historical CHECK → IOU → LINE contracts,
multi-IOU attribution, Suit governance, CRAM-PU and the memory architecture are untouched.
No new Suit, scheduler or memory engine.
