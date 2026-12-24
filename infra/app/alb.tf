resource "aws_lb" "main" {
  name               = local.name
  load_balancer_type = "application"
  subnets            = local.base.public_subnet_ids
  security_groups    = [local.base.alb_security_group_id]

  drop_invalid_header_fields = true
}

resource "aws_lb_target_group" "app" {
  name     = local.name
  vpc_id   = local.base.vpc_id
  port     = local.base.app_port
  protocol = "HTTP"

  # A server leaves the rotation after 2 failed checks: about 20 seconds
  health_check {
    path                = "/health"
    matcher             = "200"
    interval            = 10
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 2
  }

  # Time to finish open requests before a server is removed
  deregistration_delay = 30
}

# HTTP only: a certificate needs a domain name, and the project has none.
# Access is limited to the addresses in allowed_cidrs of the base stack.
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}
