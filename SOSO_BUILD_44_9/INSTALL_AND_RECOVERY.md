# Build 44.9 (PH6-B449-MASTER-REPAIR-001) — Installation & Recovery Guide

## Quick Verification
```bash
python3 -W error::ResourceWarning verify_build44_9.py
python3 -W error::ResourceWarning dist/build44_9.pyz version --json
```

## Transactional Journal Recovery
Production actions are stored in `production_journal.sqlite3` (SQLite WAL, `synchronous=FULL`) with an `fsync()`-anchored checkpoint at `production_journal_checkpoint.json`. After an interrupted session, invoke `ProductionActionJournal.recover_interrupted()` or `python3 dist/build44_9.pyz journal --json` to verify hash-chain continuity and checkpoint alignment.
