output "instance_id" { value = try(aws_instance.runtime[0].id, null) }
output "release_bucket" { value = aws_s3_bucket.release.id }
output "interface_endpoints" { value = { for k, v in aws_vpc_endpoint.interface : k => v.id } }
output "s3_endpoint" { value = aws_vpc_endpoint.s3.id }
