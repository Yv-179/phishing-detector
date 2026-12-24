resource "aws_db_subnet_group" "main" {
  name       = var.name
  subnet_ids = aws_subnet.private[*].id
}

# RDS would create this group by itself, but then terraform destroy would leave it behind
resource "aws_cloudwatch_log_group" "db" {
  name              = "/aws/rds/instance/${var.name}/postgresql"
  retention_in_days = 7
}

resource "aws_db_instance" "main" {
  identifier     = var.name
  engine         = "postgres"
  engine_version = "17"
  instance_class = "db.t4g.micro"

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = "phishing"
  username = "phishing"
  # RDS creates the password in Secrets Manager, so it never appears in the code or the state
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  multi_az               = var.db_multi_az

  backup_retention_period         = 1
  enabled_cloudwatch_logs_exports = ["postgresql"]

  # Demo settings: production would keep a final snapshot and block deletion
  skip_final_snapshot = true
  deletion_protection = false
  apply_immediately   = true

  depends_on = [aws_cloudwatch_log_group.db]
}
