"""Explicit synthetic receipt seam for earlier mocked AWS/TF tests. Never shipped in runtime."""
from unittest.mock import patch
from core import policy_gate as pg
from core.contract_io import digest
from schemas.policy import PolicyReceipt,CHECK_IDS

PIN="e"*64
def fake_evaluate(raw,artifact,selection,release_sha,work):
    return PolicyReceipt(plan_id=artifact.plan_id,plan_sha256=artifact.plan_sha256,plan_json_sha256=pg.sha(raw),
        config_sha256=artifact.config_sha256,release_sha256=release_sha,selection_sha256=digest(selection),
        policy_bundle_sha256=PIN,checkov_output_sha256="f"*64,opa_output_sha256="d"*64,
        checkov_passed=CHECK_IDS,opa_allow=True)
def fake_verify(policy,artifact,selection,release_sha):
    with patch.object(pg,"bundle",return_value=PIN):
        return pg.verify_receipt(policy,artifact,selection,release_sha)
