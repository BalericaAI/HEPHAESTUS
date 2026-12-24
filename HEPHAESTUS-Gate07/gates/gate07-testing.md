# Gate 07 — Engineering Verification Record

## Observed offline results

| Check | Result |
|---|---|
| Merge Gates 02–06, apply earlier compatibility/CLI patches and Gate 07 patch | PASS |
| Runtime Python | CPython 3.12.16 |
| Hash-locked dependency installation | PASS; 12 pinned packages |
| Gate 07 unit and integration fixtures | 32/32 PASS |
| Gate 06 regression | 39/39 PASS |
| Gate 05 regression | 59/59 PASS; all 10 exported schemas verified |
| Gate 03 and Gate 04 unit regressions | 19/19 PASS |
| Total automated checks | 149 tests passed |
| Build real release archive using synthetic approved target | PASS; 47,592,080 bytes |
| Archive digest and embedded target inspection | PASS |
| Gate 04 bootstrap archive extraction | PASS |
| Import installed vendored Python libraries and reasoning flow without site packages | PASS |
| CLI help | PASS; identity, heartbeat, discover, reason present |

Synthetic archive SHA-256:
23ef0fc3bd64d211e355235267198924dedc9dd620ddc50f6cc314aa11efd7b2

This digest identifies only the test artifact. It is NOT an approved release
for a real account. The operator generates and reviews the actual target
and builds a new archive. The test archive is not included in the merge ZIP.

## Covered boundaries

- Controlled admission and unsupported/ambiguous input, extra instructions.
- Intent agreement (including type and name), unapproved authority and unsafe
  proposal, malformed/unsupported decisions, and clarified requests.
- Exact real SDK Converse request shape through Botocore Stubber.
- No retries on simulated throttle, bounded call order, prompt and response
  limits, usage validation, no non-text/tool/multiblock/fenced output.
- Positive mocked two-stage flow with the actual Gate 06 collector.
- Incomplete discovery, absent candidates, unknown alias, policy mismatch,
  stale inventory after inference and absence of cloud identifiers in prompts.
- Prior Gate 06 discovery, Gate 05 typed contracts, and Gate 03/04 regressions.

All AWS and model responses in automated tests were fixtures/stubs. No real
AWS accounts were accessed, no Bedrock calls were placed, no Terraform
cloud plans were run and no cloud resources were created, changed or deleted.
Real model compatibility, conditional upload, reviewed policy rotation, SSM
bootstrap, live inference and end-to-end acceptance must be demonstrated in
the authorized student sandbox according to gate07.md. No live gate pass
is claimed.
