"""Controlled natural-language admission; not a general-purpose NLP parser."""
import re
from schemas.request import IntentProposal, PrivateEC2Parameters

MAX_INPUT=1024
# Full match prevents append/injection and silent reinterpretation of unsupported
# requirements. Only synthetic lab names; do not include sensitive names/data.
PATTERN=re.compile(
    r"(?:Create|Provision|Propose) (?:one|a|1) private Ubuntu 24\.04 EC2 instance "
    r"named (?P<name>heph-[a-z0-9][a-z0-9-]{0,33}) "
    r"(?:using|with instance type) (?P<instance>t3\.(?:micro|small|medium)) "
    r"with (?P<size>[0-9]{2}) GiB (?:of )?encrypted (?:root )?EBS, "
    r"IMDSv2 required, and monitoring enabled\.?",
    re.IGNORECASE|re.ASCII)

class ReasoningRejected(ValueError):
    """Stable application error. Never initialize this from raw model text."""

def admit(raw: bytes):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_INPUT:
        raise ReasoningRejected("UNSUPPORTED_OR_AMBIGUOUS_INPUT")
    try:
        text=raw.decode("ascii")
    except UnicodeError:
        raise ReasoningRejected("UNSUPPORTED_OR_AMBIGUOUS_INPUT") from None
    # Allow exactly one trailing newline from the shell; never discard other lines.
    if text.endswith("\n"):text=text[:-1]
    if text.endswith("\r"):text=text[:-1]
    m=PATTERN.fullmatch(text)
    if not m or not 20<=int(m["size"])<=50 or m["name"]!=m["name"].lower():
        raise ReasoningRejected("UNSUPPORTED_OR_AMBIGUOUS_INPUT")
    p=IntentProposal(schema_version="1.0",resource_type="ec2",
        parameters=PrivateEC2Parameters(name=m["name"],instance_type=m["instance"].lower(),
            operating_system="ubuntu-24.04",subnet_type="private",public_ip=False,
            ebs_encrypted=True,ebs_size_gb=int(m["size"]),imds_tokens="required",monitoring=True))
    return text,p
