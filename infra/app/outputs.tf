output "url" {
  value = "http://${aws_lb.main.dns_name}"
}

output "autoscaling_group_name" {
  value = aws_autoscaling_group.app.name
}

output "target_group_arn" {
  value = aws_lb_target_group.app.arn
}
