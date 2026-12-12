# Lessons

Every bug found in review, CI or production gets one entry here, newest first.
Each entry ends in a fix that stays: a test, or a one-line rule.

Keep the file small:

- A lesson that became a test can be cut down to one line.
- A lesson that keeps coming back moves into `CLAUDE.md` as a rule.

## Entry format

```text
<YYYY-MM-DD> | found in: <review | CI | production>
What broke: <one line: what went wrong, and where>
Fix: <the test that now catches it, with its path, or "none">
Rule: <a one-line rule, or "none needed">
```

## Entries

### Encrypt backfill crashed on rows already encrypted

```text
2026-12-12 | found in: CI
What broke: the backfill used a name imported only inside another function, so it crashed on any row that was already encrypted and could not be run twice (scripts/data_ops/encrypt_existing_sensitive_data.py)
Fix: tests/test_security_encryption.py::StorageEncryptionTest::test_backfill_script_run_again_skips_rows_that_are_already_encrypted
Rule: none needed (the lint stage catches an undefined name)
```

### Calendar tests failed once the real date moved on

```text
2026-12-12 | found in: CI
What broke: two tests passed a fixed "now" but the saved memory took the real date as its start, so a weekly habit was "not begun yet" (tests/test_memory_dates.py)
Fix: the two tests now set valid_from; none in code, the code was right
Rule: a test with a fixed "now" must also fix every date the code reads from the saved row
```
