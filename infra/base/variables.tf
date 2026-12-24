variable "name" {
  description = "Prefix for resource names"
  type        = string
  default     = "phishing-detector"
}

variable "region" {
  description = "AWS region"
  type        = string
  default     = "eu-north-1"
}

variable "aws_profile" {
  description = "AWS CLI profile. Sign in first with: aws login --profile phishing"
  type        = string
  default     = "phishing"
}

variable "account_id" {
  description = "The only AWS account this stack may run in"
  type        = string
}

variable "allowed_cidrs" {
  description = "Addresses that may open the website, for example your own IP as 1.2.3.4/32"
  type        = list(string)

  validation {
    condition     = length(var.allowed_cidrs) > 0 && !contains(var.allowed_cidrs, "0.0.0.0/0")
    error_message = "List specific addresses. The site has no login, so it must not be open to everyone."
  }
}

variable "alert_email" {
  description = "Address that receives budget alerts and CloudWatch alarms"
  type        = string
}

variable "budget_limit_usd" {
  description = "Monthly budget. An alert only: AWS does not stop resources when it is reached"
  type        = number
  default     = 20
}

variable "db_multi_az" {
  description = "Keep a standby database in the second AZ. Doubles the database price"
  type        = bool
  default     = false
}

variable "gmail_addon_audience" {
  description = "OAuth client ID of the Gmail add-on, printed by printAudience in Code.gs. Leave out to turn the add-on off"
  type        = string
  default     = null
}
