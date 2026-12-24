# Copy to terraform.tfvars and fill in. terraform.tfvars is never committed.
account_id    = "123456789012"
allowed_cidrs = ["203.0.113.10/32"] # your IP: curl https://checkip.amazonaws.com
alert_email   = "you@example.com"
db_multi_az   = true # standby database in the second AZ, about $0.4 more per day

# Optional, see docs/gmail-addon.md
# gmail_addon_audience = "1234567890-example.apps.googleusercontent.com"
