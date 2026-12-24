"""Plan metadata only. No executable paths, credentials or raw Terraform JSON."""
from typing import Annotated, Literal
from pydantic import Field, model_validator
from schemas.common import (Correlated, Contract, Digest, Commit, Count, PlanId,
                            Timestamp, AccountId, Region)

class ChangeCounts(Contract):
    create: Count
    update: Count
    delete: Count
    replace: Count
    read: Count
    no_op: Count

class ResourceChange(Contract):
    resource_type: Literal["aws_instance", "aws_ebs_volume", "aws_volume_attachment"]
    action: Literal["create", "update", "delete", "replace", "read", "no_op"]

class PlanSummary(Correlated):
    plan_id: PlanId
    counts: ChangeCounts
    changes: Annotated[tuple[ResourceChange, ...], Field(max_length=32)]
    redaction_status: Literal["REDACTED"]

    @model_validator(mode="after")
    def counts_match(self):
        for action in type(self.counts).model_fields:
            if getattr(self.counts, action) != sum(c.action == action for c in self.changes):
                raise ValueError("inconsistent plan counts")
        return self

class PlanArtifact(Correlated):
    plan_id: PlanId
    created_at: Timestamp
    source_commit: Commit
    module_selection_sha256: Digest
    config_sha256: Digest
    plan_sha256: Digest
    summary_sha256: Digest
    terraform_version: Literal["1.14.8"]
    provider_version: Literal["6.66.0"]
    backend_key: Literal["dev/managed/ec2/terraform.tfstate"]
    # Logical reference only; later protected storage resolves the key.
    artifact_key: Annotated[str, Field(pattern=r"^plans/plan-[0-9a-f]{32}/[0-9a-f]{64}\.tfplan$")]

    @model_validator(mode="after")
    def canonical_key(self):
        if self.artifact_key != f"plans/{self.plan_id}/{self.plan_sha256}.tfplan":
            raise ValueError("artifact key is not digest-bound")
        return self
