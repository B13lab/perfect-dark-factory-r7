# Verifier state

- **Task:** Stage 1 baseline verdict on `d0c9d6e2cbcfaf832a59a037e39a3be1b10af100`
- **Verdict:** Baseline **PASS** (with non-blocking NOTE on S1-066 unkeyed export checksum)
- **Last verified revision:** `d0c9d6e2cbcfaf832a59a037e39a3be1b10af100` (built from clean clone `C:\df\r7\work\clean-s1-d0c9d6e2`)
- **Verdict notes branch:** `stage-1-verdict` (branched from `d0c9d6e2cbcfaf832a59a037e39a3be1b10af100`, only `notes/` modified)
- **Raw outputs:**
  - Official checker: `C:\df\r7\work\checks\s1-d0c9d6e2\report.json` (8/8 pass, stage-2 probe fail, overshoot null)
  - `verify_stage1.py` run 1: `C:\df\r7\work\verify-s1-d0c9d6e2-run1\verify-stage1-all.json` (22/22 pass, loss `1725613142`, slowest `86.13 ms`)
  - `verify_stage1.py` run 2: `C:\df\r7\work\verify-s1-d0c9d6e2-run2\verify-stage1-all.json` (22/22 pass, loss `1725613142`, slowest `97.73 ms`)
- **Open items:** None blocking Stage 1. Lead can merge/lock Stage 1 (per `notes/decisions.md`, candidate budget is zero on stages 1 and 2).
- **Next action:** Lead merges `d0c9d6e2cbcfaf832a59a037e39a3be1b10af100` + `stage-1-verdict` notes into `main`, records final Stage 1 lock if desired, and opens Stage 2.
