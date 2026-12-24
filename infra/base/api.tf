# HTTPS entry for the Gmail add-on. Created only when gmail_addon_audience is set.
#
# Google signs an identity token for the add-on. API Gateway checks the signature, the
# expiry and that the token was made for our add-on. There is no shared password.
#
# A Lambda function runs the same detector as the website. A VPC link to the load balancer
# was tried first and returned 503: it needs an internal load balancer, and ours is public.

locals {
  gmail_addon = var.gmail_addon_audience == null ? 0 : 1
  repo        = "${path.module}/../.."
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

resource "aws_apigatewayv2_integration" "gmail" {
  count = local.gmail_addon

  api_id                 = aws_apigatewayv2_api.gmail[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.gmail[0].invoke_arn
  payload_format_version = "2.0"
}

# The only open path
resource "aws_apigatewayv2_route" "scan" {
  count = local.gmail_addon

  api_id             = aws_apigatewayv2_api.gmail[0].id
  route_key          = "POST /api/scan"
  target             = "integrations/${aws_apigatewayv2_integration.gmail[0].id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.google[0].id
}

# The package holds only the detector, the texts of the report and the handler
data "archive_file" "gmail" {
  type        = "zip"
  output_path = "${path.module}/.terraform/gmail-api.zip"

  dynamic "source" {
    for_each = setunion(
      fileset(local.repo, "detector/*.py"),
      fileset(local.repo, "gmail_api/*.py"),
      ["app/__init__.py", "app/presentation.py"],
    )

    content {
      filename = source.value
      content  = file("${local.repo}/${source.value}")
    }
  }
}

resource "aws_lambda_function" "gmail" {
  count = local.gmail_addon

  function_name    = "${var.name}-gmail"
  role             = aws_iam_role.gmail[0].arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "gmail_api.handler.handler"
  filename         = data.archive_file.gmail.output_path
  source_code_hash = data.archive_file.gmail.output_base64sha256
  memory_size      = 512
  timeout          = 15

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.gmail[0].name
  }

  depends_on = [aws_iam_role_policy.gmail]
}

resource "aws_lambda_permission" "gmail" {
  count = local.gmail_addon

  statement_id  = "AllowGmailApi"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.gmail[0].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.gmail[0].execution_arn}/*/POST/api/scan"
}

resource "aws_cloudwatch_log_group" "gmail" {
  count = local.gmail_addon

  name              = "/${var.name}/gmail-api"
  retention_in_days = 7
}

# The function may only write its own log. It cannot reach the database or any secret.
resource "aws_iam_role" "gmail" {
  count = local.gmail_addon

  name = "${var.name}-gmail"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "gmail" {
  count = local.gmail_addon

  name = "write-log"
  role = aws_iam_role.gmail[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.gmail[0].arn}:*"
    }]
  })
}

resource "aws_cloudwatch_metric_alarm" "gmail_errors" {
  count = local.gmail_addon

  alarm_name        = "${var.name}-gmail-errors"
  alarm_description = "The Gmail scan function fails. Check the log group /${var.name}/gmail-api."

  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.gmail[0].function_name }
  statistic           = "Sum"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  period              = 60
  evaluation_periods  = 1
  treat_missing_data  = "notBreaching"

  alarm_actions = [aws_sns_topic.alerts.arn]
  ok_actions    = [aws_sns_topic.alerts.arn]
}
