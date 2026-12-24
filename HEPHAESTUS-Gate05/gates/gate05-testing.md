# Gate 05 — Engineering verification

**Mode:** Offline engineering acceptance. This is not a live AWS deployment,
cloud authorization, real Terraform plan, or independently verified evidence
certificate.

## Observed results

| Check | Result |
|---|---|
| Python | 3.12.16 on Linux |
| Fresh isolated install | PASS — hash-locked five binary-wheel dependencies |
| Pydantic | 2.13.4; pydantic-core 2.46.4 |
| Gate 05 unit tests | PASS — 18 tests |
| Gate 05 security/negative tests | PASS — 41 tests |
| Total Gate 05 | PASS — 59 tests |
| JSON Schema regeneration/byte comparison | PASS — 10 schemas |
| Valid intent fixture | PASS — SCHEMA_VALID, exit 0 |
| Invalid public-IP fixture | PASS — SCHEMA_INVALID, exit 2 |
| Synthetic seven-stage workflow | PASS — terminal AWAITING_APPROVAL; no apply authority |
| Merge with Gates 02–04 release sources | PASS — no colliding paths |
| Gate 03 identity patch from Gate 04 | PASS — applied in isolated merged source tree |
| Gate 03/04 regression suite | PASS — 19 tests against merged sources |
| Re-run Gate 05 after merge | PASS — 59 tests |
| Live AWS/Bedrock calls, Terraform plan/apply | NOT PERFORMED; out of Gate 05 scope |
| Private EC2 runtime update | NOT PERFORMED; Gate 04 release unchanged |
| CI runner execution | NOT PERFORMED; use the offline checker in CI later |

Installed dependencies in the isolated verification environment:

- annotated-types 0.8.0
- pydantic 2.13.4
- pydantic-core 2.46.4
- typing-extensions 4.16.0
- typing-inspection 0.4.5

The environment was initially created with the five exact versions from the
Gate 05 lockfile, and subsequently extended using the unchanged Gate 04
lockfile for the regression run. Neither setup requires AWS credentials.

## Sample acceptance result

~~~json
{
  "status": "GATE05_OFFLINE_PASS",
  "tests": 59,
  "schemas": 10,
  "demo": "AWAITING_APPROVAL",
  "deployment_authorized": false
}
~~~

Unit tests cover round-trip serialization, canonical digests, immutable
nested models and arrays, correlation, graph data, typed evidence and valid
transitions. Security tests contain multiple subcases for unknown fields,
strict scalar types, malformed/oversized/deep JSON, duplicate keys, scope,
staleness, graph errors, unsafe resource selection, plan substitution,
destructive plans, history rewrites, forged evidence and illegal states.

The simulated producer context, clock, inventory, plan metadata, source
references and catalog pins are deliberately synthetic. Test results do not
establish actual AWS inventory completeness, AMI trust, real plan digest or
redaction accuracy, authentication of upstream producers, deployed runtime
isolation, or permission enforcement. Later gates must supply and verify
those capabilities, and Gate 04 live acceptance still stands independently.
