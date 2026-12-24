# Approved reference: a single EC2 instance; no IAM, network or separate EBS resource.
resource "aws_instance" "this" {
  ami                         = var.ami_id
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = [var.security_group_id]
  associate_public_ip_address = false
  monitoring                  = true
  source_dest_check           = true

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
    volume_size           = var.ebs_size_gb
    delete_on_termination = true
  }

  credit_specification {
    cpu_credits = "standard"
  }

  tags = {
    Name        = var.name
    Project     = "HEPHAESTUS"
    Environment = "dev"
    ManagedBy   = "Terraform"
    Module      = "aws.ec2.private"
  }

  volume_tags = {
    Name        = var.name
    Project     = "HEPHAESTUS"
    Environment = "dev"
    ManagedBy   = "Terraform"
    Module      = "aws.ec2.private"
  }
}
