# HTTPS entry for the Gmail add-on. Created only when gmail_addon_audience is set.
# It lives in the base stack, so its address stays the same when the app stack is replaced.
#
# Google signs an identity token for the add-on. API Gateway checks the signature, the
# expiry and that the token was made for our add-on. There is no shared password.

locals {
  gmail_addon = var.gmail_addon_audience == null ? 0 : 1
}

resource "aws_apigatewayv2_api" "gmail" {
  count = local.gmail_addon

  name          = "${var.name}-gmail"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_authorizer" "google" {
  count = local.gmail_addon

  api_id           = aws_apigatewayv2_api.gmail[0].id
  name             = "google"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    issuer   = "https://accounts.google.com"
    audience = [var.gmail_addon_audience]
  }
}

resource "aws_apigatewayv2_stage" "gmail" {
  count = local.gmail_addon

  api_id      = aws_apigatewayv2_api.gmail[0].id
  name        = "$default"
  auto_deploy = true

  # Enough for a person, too little for an attack
  default_route_settings {
    throttling_rate_limit  = 5
    throttling_burst_limit = 10
  }
}

# The API reaches the load balancer from inside the network, through a VPC link
resource "aws_security_group" "api" {
  count = local.gmail_addon

  name        = "${var.name}-api"
  description = "VPC link of the Gmail API"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${var.name}-api" }
}

resource "aws_vpc_security_group_egress_rule" "api_to_alb" {
  count = local.gmail_addon

  security_group_id            = aws_security_group.api[0].id
  description                  = "To the load balancer"
  referenced_security_group_id = aws_security_group.alb.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
}

resource "aws_vpc_security_group_ingress_rule" "alb_from_api" {
  count = local.gmail_addon

  security_group_id            = aws_security_group.alb.id
  description                  = "HTTP from the Gmail API"
  referenced_security_group_id = aws_security_group.api[0].id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
}
