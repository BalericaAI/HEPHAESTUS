"""Gate 04 exact release and geographically bounded Bedrock permissions."""
import re

def artifact_bucket(account, region):
    return f"heph-dev-runtime-{account}-{region}"

def artifact_key(digest):
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid release SHA-256")
    return f"releases/{digest}.tar.gz"

def profile_contract(account, region, profile):
    if profile is None:
        return None
    arn, models = profile["arn"], profile["models"]
    prefix = f"arn:aws:bedrock:{region}:{account}:inference-profile/"
    if not arn.startswith(prefix) or not re.fullmatch(r"(us|eu|apac|au|ca|jp|us-gov|sa)\.[A-Za-z0-9.:-]+", arn[len(prefix):]):
        raise ValueError("Use an exact approved geographic system-defined profile, not global/application profile")
    if not isinstance(models, list) or not models or len(models) > 12 or models != sorted(set(models)):
        raise ValueError("Profile must contain sorted exact model ARNs")
    ids = set()
    regions = set()
    for model in models:
        match = re.fullmatch(r"arn:aws:bedrock:([a-z]{2}-[a-z]+-[0-9]+)::foundation-model/([A-Za-z0-9.:-]+)", model)
        if not match:
            raise ValueError("Unsupported destination foundation model ARN")
        regions.add(match[1]); ids.add(match[2])
    if len(ids) != 1 or set(profile) != {"arn", "models", "approved_regions"}:
        raise ValueError("Expected one model family/revision and exact approval fields")
    if sorted(regions) != profile["approved_regions"]:
        raise ValueError("Profile destination regions differ from independently approved list")
    # AWS evaluates the source model as well as destination models.
    all_models = sorted(set(models) | {f"arn:aws:bedrock:{region}::foundation-model/{next(iter(ids))}"})
    return arn, all_models, sorted(regions | {region})

def add_runtime_permissions(account, region, digest, profile, allows, fences):
    if digest:
        bucket = f"arn:aws:s3:::{artifact_bucket(account, region)}"
        obj = f"{bucket}/{artifact_key(digest)}"
        allows.append({"Sid":"ReadExactRuntimeRelease","Effect":"Allow","Action":"s3:GetObject","Resource":obj,
                       "Condition":{"StringEquals":{"aws:RequestedRegion":region,"s3:ResourceAccount":account}}})
        fences.extend([
            {"Sid":"NoOtherRuntimeObject","Effect":"Deny","Action":"s3:GetObject","NotResource":obj},
            {"Sid":"NoOtherRuntimeBucketOwner","Effect":"Deny","Action":"s3:GetObject","Resource":"*",
             "Condition":{"StringNotEquals":{"s3:ResourceAccount":account}}},
        ])
    if profile:
        arn, models, regions = profile_contract(account, region, profile)
        actions = ["bedrock:InvokeModel","bedrock:InvokeModelWithResponseStream"]
        allows.extend([
            {"Sid":"ApprovedProfile","Effect":"Allow","Action":actions,"Resource":arn,
             "Condition":{"StringEquals":{"aws:RequestedRegion":region}}},
            {"Sid":"ProfileBoundModels","Effect":"Allow","Action":actions,"Resource":models,
             "Condition":{"StringEquals":{"aws:RequestedRegion":regions,"bedrock:InferenceProfileArn":arn}}},
        ])
        fences.extend([
            {"Sid":"NoOtherProfileResource","Effect":"Deny","Action":actions,"NotResource":[arn,*models]},
            {"Sid":"NoDirectDestinationModel","Effect":"Deny","Action":actions,"Resource":models,
             "Condition":{"StringNotEquals":{"bedrock:InferenceProfileArn":arn}}},
            {"Sid":"ProfileSourceOnly","Effect":"Deny","Action":actions,"Resource":arn,
             "Condition":{"StringNotEquals":{"aws:RequestedRegion":region}}},
            {"Sid":"NoUnapprovedProfileRegion","Effect":"Deny","Action":actions,"Resource":"*",
             "Condition":{"StringNotEquals":{"aws:RequestedRegion":regions}}},
        ])
