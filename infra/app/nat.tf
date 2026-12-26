# The servers reach ECR, SSM, CloudWatch and Secrets Manager through a NAT Gateway.
# It works in one direction only: nobody can open a connection from the internet to a server.
# One gateway per zone, so a zone failure does not cut off the servers in the other zone.

resource "aws_eip" "nat" {
  count = length(local.base.public_subnet_ids)

  domain = "vpc"

  tags = { Name = "${local.name}-nat-${count.index}" }
}

resource "aws_nat_gateway" "main" {
  count = length(local.base.public_subnet_ids)

  subnet_id     = local.base.public_subnet_ids[count.index]
  allocation_id = aws_eip.nat[count.index].id

  tags = { Name = "${local.name}-${count.index}" }
}

resource "aws_route" "nat" {
  count = length(local.base.app_route_table_ids)

  route_table_id         = local.base.app_route_table_ids[count.index]
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = aws_nat_gateway.main[count.index].id
}
