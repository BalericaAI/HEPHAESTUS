module "network" {
  source     = "../../../modules/network"
  name       = "heph-dev-management"
  cidr_block = "10.40.0.0/16"
  subnets = {
    private-a = {
      cidr_block           = "10.40.10.0/24"
      availability_zone_id = var.az_a_id
    }
  }
}
