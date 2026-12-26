# Copy of the history page. Losing it is harmless: the app reads the database instead.
# That is why there is one node and no standby.
# In the base stack because it takes several minutes to create, like the database.

resource "aws_elasticache_subnet_group" "main" {
  name       = var.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_elasticache_replication_group" "main" {
  replication_group_id = var.name
  description          = "Copy of the scan history page"

  engine         = "valkey" # open source version of Redis, 20% cheaper on ElastiCache
  engine_version = "8.1"
  node_type      = "cache.t4g.micro"

  num_cache_clusters         = 1
  automatic_failover_enabled = false

  subnet_group_name  = aws_elasticache_subnet_group.main.name
  security_group_ids = [aws_security_group.cache.id]
  port               = local.cache_port

  transit_encryption_enabled = true
  at_rest_encryption_enabled = true

  apply_immediately = true
}
