# Read by the app stack

output "name" {
  value = var.name
}

output "region" {
  value = var.region
}

output "aws_profile" {
  value = var.aws_profile
}

output "account_id" {
  value = var.account_id
}

output "vpc_id" {
  value = aws_vpc.main.id
}

output "public_subnet_ids" {
  value = aws_subnet.public[*].id
}

output "app_subnet_ids" {
  value = aws_subnet.app[*].id
}

output "app_route_table_ids" {
  description = "Same order as app_subnet_ids and public_subnet_ids: one per zone"
  value       = aws_route_table.app[*].id
}

output "alb_security_group_id" {
  value = aws_security_group.alb.id
}

output "app_security_group_id" {
  value = aws_security_group.app.id
}

output "app_port" {
  value = local.app_port
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "ecr_repository_arn" {
  value = aws_ecr_repository.app.arn
}

output "db_identifier" {
  value = aws_db_instance.main.identifier
}

output "db_host" {
  value = aws_db_instance.main.address
}

output "db_name" {
  value = aws_db_instance.main.db_name
}

output "db_user" {
  value = aws_db_instance.main.username
}

output "db_secret_arn" {
  description = "Where the password is stored, not the password itself"
  value       = aws_db_instance.main.master_user_secret[0].secret_arn
}

output "cache_url" {
  description = "rediss means Redis over TLS"
  value       = "rediss://${aws_elasticache_replication_group.main.primary_endpoint_address}:${local.cache_port}"
}

output "cache_node_id" {
  value = one(aws_elasticache_replication_group.main.member_clusters)
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}

output "gmail_api_url" {
  description = "Value for the script property API_URL of the Gmail add-on"
  value       = one([for api in aws_apigatewayv2_api.gmail : "${api.api_endpoint}/api/scan"])
}
