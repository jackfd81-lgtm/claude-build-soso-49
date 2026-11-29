# Build 44.9 Stabilization 002 — Source Patch and Forensic Delta

Base archive: `build44_9_master_repair_001.zip`
Base SHA-256: `0099c86e1c1ca04388e6c2b502eaccc0b1183da6f37b5119b57c648a5087f326`
Patch status: HOST_TESTED_SOURCE_PATCH; NOT A REBUILT WHEEL OR PYZ; PI5_NOT_RUN.

## Source comparisons
- Build 44.9 341 files, all 341 identical to reconstruction archive under `08_recovered_source_tree/`.
- Build 44.3 directive shared paths 247, changed paths 9, new paths 94.
- Historical Build 44.1 second upload contains 447 ZIP members; its content was inventoried, not executed in this patch.

## RED / GREEN
- `test_idempotency_rejects_changed_arguments`: FAIL before patch; PASS after patch.
- `test_handler_scalar_does_not_count_as_success`: FAIL before patch; PASS after patch.
- Existing 161 selected tests plus two new tests: 163/163 PASS, 0 errors, under `-W error::ResourceWarning`.

## Changes
- Canonical SHA-256 request digest includes task, principal, tool, object, operation, arguments, capability, prerequisite, validator ID and mission ID.
- Existing idempotency key with absent or differing digest fails closed; legacy records need explicit migration or new keys.
- Non-dictionary handler output is not treated as success; recorded as `OUTCOME_UNKNOWN` and raises TypeError.
- Request digest is retained in final action result and uncertain-outcome records.

## Limitations and next steps
- The supplied original 44.9 archive, its wheel and PYZ remain unchanged.
- The standalone manifest in the original distribution does not describe this patch; do not overwrite the original distribution with only this source change.
- Inline callback identity is not fully represented in the request digest; production should use registered versioned validator IDs.
- Concurrent processes sharing a Suit journal require an atomic unique idempotency reservation; current lookup/append sequence does not prove race-free exactly-once execution.
- General-purpose task resume and operation-only reconciliation remain unresolved.
- Physical Pi 5, live AI providers, and GTML full-language qualification remain pending.
- Broad historical test discovery includes 63 unresolved items (34 pytest, 20 missing legacy modules, 9 missing legacy CLI paths), per supplied Build 44.9 report.
