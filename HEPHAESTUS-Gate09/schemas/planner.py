"""Gate 09 local receipt; not approval, signature or independent evidence."""
from typing import Literal
from schemas.common import Correlated,Digest,PlanId,Timestamp,Commit

class PlannerReceipt(Correlated):
    plan_id: PlanId
    created_at: Timestamp
    catalog_revision: Commit
    release_sha256: Digest
    provider_zip_sha256: Digest
    unbound_config_sha256: Digest
    bound_config_sha256: Digest
    artifact_sha256: Digest
    empty_state_identity_sha256: Digest
    state_unchanged: Literal[True]
    integrity: Literal["LOCAL_UNVERIFIED"]
    deployment_authorized: Literal[False]
