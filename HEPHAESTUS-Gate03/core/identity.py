"""Pure identity contracts; actual SDK/runtime credential delivery begins in Gate 04.

STS identifies the principal but is not an authorization decision. Region is
checked against an explicitly configured client region, not inferred from STS.
"""
import re


def role_matches(sts_arn: str, iam_role_arn: str) -> bool:
    if not isinstance(sts_arn, str) or not isinstance(iam_role_arn, str):
        return False
    role = re.fullmatch(r"arn:aws:iam::([0-9]{12}):role/(?:[^/]+/)*([^/]+)", iam_role_arn)
    session = re.fullmatch(r"arn:aws:sts::([0-9]{12}):assumed-role/([^/]+)/([^/]+)", sts_arn)
    return bool(role and session and role.group(1, 2) == session.group(1, 2))


def assert_role_session(identity: dict, expected_account: str, expected_role_arn: str | None = None):
    if not re.fullmatch(r"[0-9]{12}", expected_account) or expected_account == "000000000000":
        raise ValueError("Expected account must be independently approved.")
    arn = identity.get("Arn", "")
    if identity.get("Account") != expected_account or not re.fullmatch(
        rf"arn:aws:sts::{expected_account}:assumed-role/[^/]+/[^/]+", arn
    ):
        raise ValueError("Expected a temporary role identity in the approved account.")
    if expected_role_arn and not role_matches(arn, expected_role_arn):
        raise ValueError("Unexpected IAM role session.")
    return arn


def assert_region(client_region: str, expected_region: str):
    if not expected_region or client_region != expected_region:
        raise ValueError("AWS client region does not match approved configuration.")
