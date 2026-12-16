# Test log

**Status:** Not run. The user requested that neither the app nor tests be run during implementation.

Run these checks manually and replace each status with Pass or Fail and a short observed result:

| # | Input / scenario | Expected result | Status |
|---|---|---|---|
| 1 | Bundled sample CSV | Preview and event/department metrics render | Not run |
| 2 | Valid CSV with required columns and Yes/No attendance | File loads and attendance rate is correct | Not run |
| 3 | CSV missing `department` | Clear missing-column error | Not run |
| 4 | Empty file | Clear empty-file error | Not run |
| 5 | Header-only CSV | Clear no-data-rows error | Not run |
| 6 | Invalid attendance value | Clear invalid-value error | Not run |
| 7 | Blank feedback scores | Average excludes blanks; no crash | Not run |
| 8 | Event with zero attendees | Event appears with 0% attendance | Not run |
| 9 | Department with one registration | Department count and rate are correct | Not run |
| 10 | AI returns missing placeholders or invalid output | Clear validation message; invalid draft is not displayed | Not run |

## One prompt change and re-test

**Prompt change:** Not performed.

**Re-test cases and results:** Not run.

**Did the change help?** Not evaluated; no result is claimed.
