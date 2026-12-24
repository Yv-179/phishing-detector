output "url" {
  value = "http://${aws_lb.main.dns_name}"
}

output "dashboard_url" {
  value = "https://${local.base.region}.console.aws.amazon.com/cloudwatch/home?region=${local.base.region}#dashboards/dashboard/${local.name}"
}

output "autoscaling_group_name" {
  value = aws_autoscaling_group.app.name
}

output "target_group_arn" {
  value = aws_lb_target_group.app.arn
}
