# Each alarm answers "what is broken for the users, or about to break?"
# Every alarm sends an email when it starts and when it is over.

locals {
  alb_dimensions = {
    LoadBalancer = aws_lb.main.arn_suffix
  }
  target_dimensions = {
    LoadBalancer = aws_lb.main.arn_suffix
    TargetGroup  = aws_lb_target_group.app.arn_suffix
  }
  asg_dimensions = {
    AutoScalingGroupName = aws_autoscaling_group.app.name
  }
  db_dimensions = {
    DBInstanceIdentifier = local.base.db_identifier
  }

  # missing_data: 5XX metrics do not exist while there are no errors, so missing means good.
  # For healthy servers, missing data means that nothing reports, so it is a problem.
  alarms = {
    healthy-servers-low = {
      description  = "Fewer than ${var.min_servers} healthy servers. Check the target group and the boot log."
      namespace    = "AWS/ApplicationELB"
      metric       = "HealthyHostCount"
      dimensions   = local.target_dimensions
      statistic    = "Minimum"
      comparison   = "LessThanThreshold"
      threshold    = var.min_servers
      minutes      = 1
      missing_data = "breaching"
    }
    app-errors-5xx = {
      description  = "The application returns errors. Check the app log."
      namespace    = "AWS/ApplicationELB"
      metric       = "HTTPCode_Target_5XX_Count"
      dimensions   = local.target_dimensions
      statistic    = "Sum"
      comparison   = "GreaterThanOrEqualToThreshold"
      threshold    = 5
      minutes      = 1
      missing_data = "notBreaching"
    }
    load-balancer-errors-5xx = {
      description  = "The load balancer gets no valid answer from the servers (502, 503, 504)."
      namespace    = "AWS/ApplicationELB"
      metric       = "HTTPCode_ELB_5XX_Count"
      dimensions   = local.alb_dimensions
      statistic    = "Sum"
      comparison   = "GreaterThanOrEqualToThreshold"
      threshold    = 5
      minutes      = 1
      missing_data = "notBreaching"
    }
    slow-responses = {
      description  = "1 of 20 requests takes more than 1 second."
      namespace    = "AWS/ApplicationELB"
      metric       = "TargetResponseTime"
      dimensions   = local.target_dimensions
      statistic    = "p95"
      comparison   = "GreaterThanThreshold"
      threshold    = 1
      minutes      = 3
      missing_data = "notBreaching"
    }
    database-errors = {
      description  = "The application cannot reach the database. Scans work but are not saved."
      namespace    = local.metric_namespace
      metric       = "DatabaseErrors"
      dimensions   = {}
      statistic    = "Sum"
      comparison   = "GreaterThanOrEqualToThreshold"
      threshold    = 5 # each of the 4 processes checks 3 times a minute, so one short failure is not enough
      minutes      = 1
      missing_data = "notBreaching"
    }
    cache-errors = {
      description  = "The application cannot reach the cache. The history is read from the database."
      namespace    = local.metric_namespace
      metric       = "CacheErrors"
      dimensions   = {}
      statistic    = "Sum"
      comparison   = "GreaterThanOrEqualToThreshold"
      threshold    = 5
      minutes      = 1
      missing_data = "notBreaching"
    }
    cpu-high = {
      description  = "CPU stays above 80% although scaling starts at 60%. The maximum may be too low."
      namespace    = "AWS/EC2"
      metric       = "CPUUtilization"
      dimensions   = local.asg_dimensions
      statistic    = "Average"
      comparison   = "GreaterThanThreshold"
      threshold    = 80
      minutes      = 5
      missing_data = "missing"
    }
    memory-high = {
      description  = "The servers are running out of memory."
      namespace    = local.metric_namespace
      metric       = "mem_used_percent"
      dimensions   = local.asg_dimensions
      statistic    = "Maximum"
      comparison   = "GreaterThanThreshold"
      threshold    = 85
      minutes      = 5
      missing_data = "missing"
    }
    database-storage-low = {
      description  = "Less than 2 GB of free database storage."
      namespace    = "AWS/RDS"
      metric       = "FreeStorageSpace"
      dimensions   = local.db_dimensions
      statistic    = "Minimum"
      comparison   = "LessThanThreshold"
      threshold    = 2 * 1024 * 1024 * 1024
      minutes      = 5
      missing_data = "missing"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "main" {
  for_each = local.alarms

  alarm_name        = "${local.name}-${each.key}"
  alarm_description = each.value.description

  namespace   = each.value.namespace
  metric_name = each.value.metric
  dimensions  = each.value.dimensions

  # Percentiles such as p95 use a separate argument
  statistic          = startswith(each.value.statistic, "p") ? null : each.value.statistic
  extended_statistic = startswith(each.value.statistic, "p") ? each.value.statistic : null

  comparison_operator = each.value.comparison
  threshold           = each.value.threshold
  period              = 60
  evaluation_periods  = each.value.minutes
  treat_missing_data  = each.value.missing_data

  alarm_actions = [local.base.alerts_topic_arn]
  ok_actions    = [local.base.alerts_topic_arn]
}
