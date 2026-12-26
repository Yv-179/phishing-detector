# The CloudWatch Agent on each server sends the logs here. See cloudwatch-agent.json.

resource "aws_cloudwatch_log_group" "app" {
  name              = "/${local.name}/app"
  retention_in_days = 7
}

# Output of the boot script, to find out why a server did not start
resource "aws_cloudwatch_log_group" "boot" {
  name              = "/${local.name}/boot"
  retention_in_days = 7
}

locals {
  metric_namespace = "PhishingDetector"
}

# Metric filters count matching log lines and turn them into metrics

resource "aws_cloudwatch_log_metric_filter" "database_errors" {
  name           = "database-errors"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.event = \"scan_not_saved\" || $.event = \"database_unavailable\" }"

  metric_transformation {
    namespace     = local.metric_namespace
    name          = "DatabaseErrors"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_log_metric_filter" "cache_errors" {
  name           = "cache-errors"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.event = \"cache_unavailable\" }"

  metric_transformation {
    namespace     = local.metric_namespace
    name          = "CacheErrors"
    value         = "1"
    default_value = "0"
  }
}

# source: cache, database, or stale_cache while the database is down
resource "aws_cloudwatch_log_metric_filter" "history" {
  name           = "history"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.event = \"history\" }"

  metric_transformation {
    namespace  = local.metric_namespace
    name       = "HistoryReads"
    value      = "1"
    dimensions = { source = "$.source" }
  }
}

resource "aws_cloudwatch_log_metric_filter" "scans" {
  name           = "scans"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.event = \"scan\" }"

  metric_transformation {
    namespace  = local.metric_namespace
    name       = "Scans"
    value      = "1"
    dimensions = { verdict = "$.verdict" }
  }
}
