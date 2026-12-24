# Offline mocked provider only. Never remove mock_provider or use command=apply.
mock_provider "aws" {}

variables {
  name              = "heph-fixture"
  instance_type     = "t3.micro"
  ebs_size_gb       = 30
  ami_id            = "ami-11111111111111111"
  subnet_id         = "subnet-22222222222222222"
  security_group_id = "sg-33333333333333333"
}

run "private_reference" {
  command = plan

  assert {
    condition     = aws_instance.this.associate_public_ip_address == false && aws_instance.this.monitoring == true
    error_message = "Expected private placement and detailed monitoring."
  }
  assert {
    condition     = aws_instance.this.metadata_options[0].http_tokens == "required" && aws_instance.this.metadata_options[0].http_put_response_hop_limit == 1
    error_message = "IMDSv2 and hop limit 1 are mandatory."
  }
  assert {
    condition     = aws_instance.this.root_block_device[0].encrypted == true && aws_instance.this.root_block_device[0].volume_type == "gp3" && aws_instance.this.root_block_device[0].volume_size == 30
    error_message = "Expected encrypted 30 GiB gp3 root disk."
  }
  assert {
    condition     = aws_instance.this.tags["Project"] == "HEPHAESTUS" && aws_instance.this.tags["Environment"] == "dev"
    error_message = "Required tags missing."
  }
}

run "reject_large_disk" {
  command = plan
  variables {
    ebs_size_gb = 51
  }
  expect_failures = [var.ebs_size_gb]
}

run "reject_unapproved_type" {
  command = plan
  variables {
    instance_type = "m7i.large"
  }
  expect_failures = [var.instance_type]
}
