locals {
  c              = var.config
  bucket         = "heph-dev-runtime-${local.c.account}-${local.c.region}"
  state_bucket   = "arn:aws:s3:::heph-dev-tfstate-${local.c.account}-${local.c.region}"
  release_arn    = "arn:aws:s3:::${local.bucket}/releases/${local.c.release_sha256}.tar.gz"
  role_prefix    = "arn:aws:iam::${local.c.account}:role/heph/dev/heph-dev-"
  managed_state  = "${local.state_bucket}/dev/managed/ec2/terraform.tfstate"
  workload_state = "${local.state_bucket}/dev/workload-foundation/terraform.tfstate"
  interfaces     = toset(["ssm", "ssmmessages", "sts", "ec2", "bedrock-runtime"])
}
resource "aws_s3_bucket" "release" {
  bucket        = local.bucket
  force_destroy = false
  tags          = { Name = local.bucket, Role = "runtime-release" }
}
resource "aws_s3_bucket_ownership_controls" "release" {
  bucket = aws_s3_bucket.release.id
  rule { object_ownership = "BucketOwnerEnforced" }
}
resource "aws_s3_bucket_public_access_block" "release" {
  bucket                  = aws_s3_bucket.release.id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_server_side_encryption_configuration" "release" {
  bucket = aws_s3_bucket.release.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_versioning" "release" {
  bucket = aws_s3_bucket.release.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_policy" "release" {
  bucket = aws_s3_bucket.release.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid      = "TLSOnly", Effect = "Deny", Principal = "*", Action = "s3:*",
        Resource = [aws_s3_bucket.release.arn, "${aws_s3_bucket.release.arn}/*"],
      Condition = { Bool = { "aws:SecureTransport" = "false" } } },
      { Sid      = "SameAccountOnly", Effect = "Deny", Principal = "*", Action = "s3:*",
        Resource = [aws_s3_bucket.release.arn, "${aws_s3_bucket.release.arn}/*"],
      Condition = { StringNotEquals = { "aws:PrincipalAccount" = local.c.account } } }
    ]
  })
  depends_on = [aws_s3_bucket_public_access_block.release]
}
resource "aws_security_group" "runtime" {
  name        = "heph-dev-runtime"
  description = "No ingress; TLS only to approved endpoint SG and S3 prefix list"
  vpc_id      = local.c.vpc_id
  tags        = { Name = "heph-dev-runtime" }
}
resource "aws_security_group" "endpoints" {
  name        = "heph-dev-endpoints"
  description = "TLS from HEPH runtime only"
  vpc_id      = local.c.vpc_id
  tags        = { Name = "heph-dev-endpoints" }
}
resource "aws_vpc_security_group_ingress_rule" "endpoint_tls" {
  security_group_id            = aws_security_group.endpoints.id
  referenced_security_group_id = aws_security_group.runtime.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
}
resource "aws_vpc_security_group_egress_rule" "runtime_tls" {
  security_group_id            = aws_security_group.runtime.id
  referenced_security_group_id = aws_security_group.endpoints.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
}
resource "aws_vpc_endpoint" "interface" {
  for_each            = local.interfaces
  vpc_id              = local.c.vpc_id
  service_name        = "com.amazonaws.${local.c.region}.${each.key}"
  vpc_endpoint_type   = "Interface"
  private_dns_enabled = true
  subnet_ids          = [local.c.subnet_id]
  security_group_ids  = [aws_security_group.endpoints.id]
  tags                = { Name = "heph-dev-${each.key}" }
}
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = local.c.vpc_id
  service_name      = "com.amazonaws.${local.c.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [local.c.route_table_id]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "RuntimeRelease", Effect = "Allow", Principal = "*", Action = "s3:GetObject", Resource = local.release_arn,
      Condition = { ArnEquals = { "aws:PrincipalArn" = "${local.role_prefix}runtime" } } },
      { Sid = "PlannerList", Effect = "Allow", Principal = "*", Action = ["s3:ListBucket", "s3:GetBucketLocation"], Resource = local.state_bucket,
      Condition = { ArnEquals = { "aws:PrincipalArn" = "${local.role_prefix}planner" } } },
      { Sid      = "PlannerRead", Effect = "Allow", Principal = "*", Action = "s3:GetObject",
        Resource = [local.workload_state, local.managed_state, "${local.managed_state}.tflock"],
      Condition = { ArnEquals = { "aws:PrincipalArn" = "${local.role_prefix}planner" } } },
      { Sid      = "PlannerLock", Effect = "Allow", Principal = "*", Action = ["s3:PutObject", "s3:DeleteObject"],
        Resource = "${local.managed_state}.tflock",
      Condition = { ArnEquals = { "aws:PrincipalArn" = "${local.role_prefix}planner" } } }
    ]
  })
  tags = { Name = "heph-dev-s3" }
}
resource "aws_vpc_security_group_egress_rule" "s3_tls" {
  security_group_id = aws_security_group.runtime.id
  prefix_list_id    = aws_vpc_endpoint.s3.prefix_list_id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}
resource "aws_instance" "runtime" {
  count                       = local.c.launch ? 1 : 0
  ami                         = local.c.ami_id
  instance_type               = "t3.large"
  subnet_id                   = local.c.subnet_id
  associate_public_ip_address = false
  vpc_security_group_ids      = [aws_security_group.runtime.id]
  iam_instance_profile        = "heph-dev-runtime"
  monitoring                  = false
  user_data_replace_on_change = true
  user_data = templatefile("${path.module}/cloud-init.sh.tftpl", {
    settings_b64 = base64encode(jsonencode({
      account = local.c.account, region = local.c.region, model = local.c.model, release_sha256 = local.c.release_sha256
    }))
    bootstrap_b64 = base64encode(file("${path.module}/bootstrap.py"))
  })
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    http_protocol_ipv6          = "disabled"
    instance_metadata_tags      = "disabled"
  }
  root_block_device {
    encrypted             = true
    volume_type           = "gp3"
    volume_size           = 30
    delete_on_termination = true
  }
  credit_specification { cpu_credits = "standard" }
  tags        = { Name = "heph-dev-runtime" }
  volume_tags = { Name = "heph-dev-runtime-root" }
  depends_on = [aws_vpc_endpoint.interface, aws_vpc_endpoint.s3, aws_vpc_security_group_egress_rule.s3_tls,
    aws_vpc_security_group_egress_rule.runtime_tls, aws_vpc_security_group_ingress_rule.endpoint_tls,
  aws_s3_bucket_policy.release, aws_s3_bucket_versioning.release]
}
