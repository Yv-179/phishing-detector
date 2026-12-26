# Newest Amazon Linux 2023 image for ARM, published by AWS
data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

resource "aws_launch_template" "app" {
  name          = local.name
  image_id      = nonsensitive(data.aws_ssm_parameter.ami.value)
  instance_type = var.instance_type

  update_default_version = true
  vpc_security_group_ids = [local.base.app_security_group_id]

  iam_instance_profile {
    arn = aws_iam_instance_profile.app.arn
  }

  user_data = base64encode(templatefile("${path.module}/user_data.sh", {
    region        = local.base.region
    registry      = split("/", local.base.ecr_repository_url)[0]
    image         = "${local.base.ecr_repository_url}:${var.image_tag}"
    app_port      = local.base.app_port
    db_host       = local.base.db_host
    db_name       = local.base.db_name
    db_user       = local.base.db_user
    db_secret_arn = local.base.db_secret_arn
    cache_url     = local.base.cache_url
    agent_config = templatefile("${path.module}/cloudwatch-agent.json", {
      app_log_group    = aws_cloudwatch_log_group.app.name
      boot_log_group   = aws_cloudwatch_log_group.boot.name
      metric_namespace = local.metric_namespace
    })
  }))

  metadata_options {
    http_tokens                 = "required" # IMDSv2 only, protects the role credentials
    http_put_response_hop_limit = 2          # one extra hop, so the container can reach it
  }

  block_device_mappings {
    device_name = "/dev/xvda"

    ebs {
      volume_size = 8
      volume_type = "gp3"
      encrypted   = true
    }
  }

  # CPU metrics every minute instead of every 5 minutes
  monitoring {
    enabled = true
  }

  dynamic "tag_specifications" {
    for_each = ["instance", "volume"]

    content {
      resource_type = tag_specifications.value
      tags = {
        Name    = local.name
        Project = local.name
        Stack   = "app"
      }
    }
  }
}

resource "aws_autoscaling_group" "app" {
  name                = local.name
  min_size            = var.min_servers
  max_size            = var.max_servers
  vpc_zone_identifier = local.base.app_subnet_ids
  target_group_arns   = [aws_lb_target_group.app.arn]

  # Replace a server when the load balancer check fails, not only when the machine dies
  health_check_type         = "ELB"
  health_check_grace_period = 180

  # terraform apply finishes only when this many servers pass the load balancer check
  wait_for_elb_capacity = var.min_servers

  launch_template {
    id      = aws_launch_template.app.id
    version = aws_launch_template.app.latest_version
  }

  # New version: start a new server, wait until it is healthy, then stop an old one
  instance_refresh {
    strategy = "Rolling"

    preferences {
      min_healthy_percentage = 100
      max_healthy_percentage = 150
    }
  }

  # The servers need their permissions, the listener and a way out from the first second
  depends_on = [
    aws_iam_role_policy.app,
    aws_iam_role_policy_attachment.ssm,
    aws_iam_role_policy_attachment.cloudwatch,
    aws_lb_listener.http,
    aws_route.nat,
  ]
}

# Add a server when the average CPU passes 60%, and remove it when the load drops
resource "aws_autoscaling_policy" "cpu" {
  name                   = "${local.name}-cpu"
  autoscaling_group_name = aws_autoscaling_group.app.name
  policy_type            = "TargetTrackingScaling"

  target_tracking_configuration {
    target_value = 60

    predefined_metric_specification {
      predefined_metric_type = "ASGAverageCPUUtilization"
    }
  }
}
