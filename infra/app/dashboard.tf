# One screen, read from top to bottom:
# is it up -> do requests succeed -> how fast -> are resources enough -> what do the logs say

locals {
  alb = aws_lb.main.arn_suffix
  tg  = aws_lb_target_group.app.arn_suffix
  asg = aws_autoscaling_group.app.name
  db  = local.base.db_identifier

  blue   = "#1f77b4"
  green  = "#2ca02c"
  orange = "#ff7f0e"
  red    = "#d62728"

  # Each graph takes a third of the row
  graphs = [
    {
      title = "Healthy servers"
      stat  = "Minimum"
      metrics = [
        ["AWS/ApplicationELB", "HealthyHostCount", "TargetGroup", local.tg, "LoadBalancer", local.alb, { label = "Healthy", color = local.green }],
        ["AWS/ApplicationELB", "UnHealthyHostCount", "TargetGroup", local.tg, "LoadBalancer", local.alb, { label = "Unhealthy", color = local.red, stat = "Maximum" }],
      ]
    },
    {
      title = "Requests per minute"
      stat  = "Sum"
      metrics = [
        ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", local.alb, { label = "Requests" }],
      ]
    },
    {
      title = "Responses by result"
      stat  = "Sum"
      metrics = [
        ["AWS/ApplicationELB", "HTTPCode_Target_2XX_Count", "LoadBalancer", local.alb, { label = "2XX success", color = local.green }],
        ["AWS/ApplicationELB", "HTTPCode_Target_4XX_Count", "LoadBalancer", local.alb, { label = "4XX bad request", color = local.orange }],
        ["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", "LoadBalancer", local.alb, { label = "5XX from the app", color = local.red }],
        ["AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", "LoadBalancer", local.alb, { label = "5XX from the load balancer", color = "#8c1a1a" }],
      ]
    },
    {
      title = "Response time (seconds)"
      stat  = "p95"
      metrics = [
        ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", local.alb, { label = "p95" }],
        ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", local.alb, { label = "Median", stat = "p50" }],
      ]
    },
    {
      title = "Server CPU (%)"
      stat  = "Average"
      metrics = [
        ["AWS/EC2", "CPUUtilization", "AutoScalingGroupName", local.asg, { label = "Average" }],
        ["AWS/EC2", "CPUUtilization", "AutoScalingGroupName", local.asg, { label = "Busiest server", stat = "Maximum" }],
      ]
    },
    {
      title = "Server memory and disk (%)"
      stat  = "Maximum"
      metrics = [
        [local.metric_namespace, "mem_used_percent", "AutoScalingGroupName", local.asg, { label = "Memory" }],
        [local.metric_namespace, "disk_used_percent", "AutoScalingGroupName", local.asg, { label = "Disk" }],
      ]
    },
    {
      title = "Database CPU (%)"
      stat  = "Average"
      metrics = [
        ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", local.db, { label = "CPU" }],
      ]
    },
    {
      title = "Database connections and errors"
      stat  = "Maximum"
      metrics = [
        ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", local.db, { label = "Connections" }],
        [local.metric_namespace, "DatabaseErrors", { label = "Errors seen by the app", stat = "Sum", color = local.red }],
      ]
    },
    {
      title = "Scans by verdict"
      stat  = "Sum"
      metrics = [
        [local.metric_namespace, "Scans", "verdict", "clean", { label = "Clean", color = local.green }],
        [local.metric_namespace, "Scans", "verdict", "suspicious", { label = "Suspicious", color = local.orange }],
        [local.metric_namespace, "Scans", "verdict", "phishing", { label = "Phishing", color = local.red }],
      ]
    },
    {
      title = "Where the history page came from"
      stat  = "Sum"
      metrics = [
        [local.metric_namespace, "HistoryReads", "source", "cache", { label = "Cache", color = local.green }],
        [local.metric_namespace, "HistoryReads", "source", "database", { label = "Database", color = local.blue }],
        [local.metric_namespace, "HistoryReads", "source", "stale_cache", { label = "Old copy, database down", color = local.orange }],
      ]
    },
    {
      title = "Cache CPU and memory (%)"
      stat  = "Average"
      metrics = [
        ["AWS/ElastiCache", "CPUUtilization", "CacheClusterId", local.base.cache_node_id, { label = "CPU" }],
        ["AWS/ElastiCache", "DatabaseMemoryUsagePercentage", "CacheClusterId", local.base.cache_node_id, { label = "Memory" }],
      ]
    },
    {
      title = "Cache connections and errors"
      stat  = "Maximum"
      metrics = [
        ["AWS/ElastiCache", "CurrConnections", "CacheClusterId", local.base.cache_node_id, { label = "Connections" }],
        [local.metric_namespace, "CacheErrors", { label = "Errors seen by the app", stat = "Sum", color = local.red }],
      ]
    },
  ]
}

resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = local.name

  dashboard_body = jsonencode({
    start = "-PT1H"
    widgets = concat(
      [{
        type   = "alarm"
        x      = 0
        y      = 0
        width  = 24
        height = 3
        properties = {
          title  = "Alarms"
          alarms = [for alarm in aws_cloudwatch_metric_alarm.main : alarm.arn]
        }
      }],
      [for index, graph in local.graphs : {
        type   = "metric"
        x      = (index % 3) * 8
        y      = 3 + floor(index / 3) * 6
        width  = 8
        height = 6
        properties = {
          title   = graph.title
          region  = local.base.region
          view    = "timeSeries"
          period  = 60
          stat    = graph.stat
          metrics = graph.metrics
          yAxis   = { left = { min = 0 } }
        }
      }],
      [{
        type   = "log"
        x      = 0
        y      = 3 + ceil(length(local.graphs) / 3) * 6
        width  = 24
        height = 6
        properties = {
          title  = "Latest errors in the app log"
          region = local.base.region
          view   = "table"
          query  = <<-QUERY
            SOURCE '${aws_cloudwatch_log_group.app.name}'
            | filter level = "ERROR"
            | fields @timestamp, server, event, path, status, reason, trace_id
            | sort @timestamp desc
            | limit 20
          QUERY
        }
      }],
    )
  })
}
