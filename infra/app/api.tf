# Connects the Gmail API of the base stack to the load balancer. Only one path is open.

locals {
  # The outputs are missing while the add-on is turned off
  gmail_addon = try(local.base.gmail_api_id, null) == null ? 0 : 1
}

resource "aws_apigatewayv2_vpc_link" "gmail" {
  count = local.gmail_addon

  name               = "${local.name}-gmail"
  subnet_ids         = local.base.public_subnet_ids
  security_group_ids = [local.base.api_security_group_id]
}

resource "aws_apigatewayv2_integration" "gmail" {
  count = local.gmail_addon

  api_id             = local.base.gmail_api_id
  integration_type   = "HTTP_PROXY"
  integration_method = "POST"
  integration_uri    = aws_lb_listener.http.arn
  connection_type    = "VPC_LINK"
  connection_id      = aws_apigatewayv2_vpc_link.gmail[0].id
}

resource "aws_apigatewayv2_route" "scan" {
  count = local.gmail_addon

  api_id             = local.base.gmail_api_id
  route_key          = "POST /api/scan"
  target             = "integrations/${aws_apigatewayv2_integration.gmail[0].id}"
  authorization_type = "JWT"
  authorizer_id      = local.base.gmail_authorizer_id
}
