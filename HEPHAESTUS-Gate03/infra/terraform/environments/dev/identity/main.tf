# Per-role customer-managed policies are permissions boundaries, not grants.
resource "aws_iam_policy" "boundary" {
  for_each    = local.roles
  name        = "heph-dev-${each.key}-boundary"
  path        = local.path
  description = "Gate 03 maximum permission boundary for ${each.key}"
  policy      = jsonencode(each.value.boundary)
}

# The EC2 service trust is established first because discovery/planner
# reference the concrete runtime role ARN. No EC2 is launched in Gate 03.
resource "aws_iam_role" "runtime" {
  name                 = "heph-dev-runtime"
  path                 = local.path
  assume_role_policy   = jsonencode(local.roles.runtime.trust)
  permissions_boundary = aws_iam_policy.boundary["runtime"].arn
  max_session_duration = 3600
}

resource "aws_iam_role" "other" {
  for_each             = { for name, role in local.roles : name => role if name != "runtime" }
  name                 = "heph-dev-${each.key}"
  path                 = local.path
  assume_role_policy   = jsonencode(each.value.trust)
  permissions_boundary = aws_iam_policy.boundary[each.key].arn
  max_session_duration = 3600

  depends_on = [aws_iam_role.runtime]
}

locals {
  role_names = merge({ runtime = aws_iam_role.runtime.name }, {
    for name, role in aws_iam_role.other : name => role.name
  })
  role_arns = merge({ runtime = aws_iam_role.runtime.arn }, {
    for name, role in aws_iam_role.other : name => role.arn
  })
}

resource "aws_iam_role_policy" "grants" {
  for_each = local.roles
  name     = "heph-gate03-grants"
  role     = local.role_names[each.key]
  policy   = jsonencode(each.value.grants)
}

resource "aws_iam_instance_profile" "runtime" {
  name = aws_iam_role.runtime.name
  path = local.path
  role = aws_iam_role.runtime.name
}
