variable "config" {
  type = object({
    account        = string
    region         = string
    vpc_id         = string
    subnet_id      = string
    route_table_id = string
    ami_id         = string
    release_sha256 = string
    model          = string
    launch         = bool
  })
}
