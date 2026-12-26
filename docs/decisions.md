# Decisions

Each decision with its reason, its price and what a production system would do differently.

## Availability

| Decision | Why | Price or limit |
|---|---|---|
| Two servers in two Availability Zones, in an Auto Scaling Group | One server or one zone can fail and the site keeps working. Failed servers are replaced without a person | Two small servers instead of one |
| `health_check_type = "ELB"` | The default only notices a dead machine. This one also replaces a server on which the app stopped | A wrong health check could replace good servers |
| `/health` does not check the database | If it did, a database failure would make every server look broken and Auto Scaling would replace them for nothing | A separate `/ready` path and an alarm cover the database |
| Multi-AZ database | RDS keeps a standby in the second zone and switches to it. In two tests, saved scans were kept. In the second one, reading from the database worked again after about 20 seconds | Doubles the price of the database instance |
| Scanning works without the database | Scanning is the main job. A missing history should not stop it | Scans from that time are not saved, and the page says so |
| New servers start before old ones stop | Deployments had no failed request in 679 requests | A third server runs for a few minutes |

## Cache

The load tests showed that the database is not a bottleneck: it stayed below 36% CPU. So the cache is here for reliability, not for speed.

| Decision | Why | Price or limit |
|---|---|---|
| ElastiCache keeps a copy of the history page | When the database is down, the page shows the last copy and says so, instead of an error | Opening a single scan still needs the database |
| A copy is used for 10 seconds, and replaced after every scan | A new scan appears at once, and many visitors cause one query | If two scans are saved at the same moment, one can appear up to 10 seconds late |
| The app works without the cache | It waits at most half a second per attempt, then leaves the cache alone for 10 seconds and reads the database. It treats a failed database the same way | Another failure to monitor, so it has its own alarm |
| One node, no standby | Losing a copy is harmless | After a node failure there is no copy until it is replaced |
| Valkey, not Redis OSS | Same protocol, open source, and 20% cheaper on ElastiCache | None |
| TLS, and only the servers can connect | The list contains senders and subjects | No password on the cache. Production: sign in with IAM |

## Permissions

| Decision | Why | Price or limit |
|---|---|---|
| IAM role for the servers | Temporary credentials that AWS rotates. No access keys exist in the code, the image or on the servers | None |
| Our own policy lists exact resources | The servers can read one secret and pull from one repository | `ecr:GetAuthorizationToken` must use `*`, because AWS does not support limiting it |
| AWS managed policies for SSM and CloudWatch | Standard and maintained by AWS | They allow more than we use. Production could replace them with smaller ones |
| `aws login` for people | Temporary credentials from the console sign-in, so no IAM user was needed | Sign in again when the session ends |

## Security

| Decision | Why | Price or limit |
|---|---|---|
| Security groups refer to each other | Load balancer to servers to database. It stays correct when servers and their addresses change | None |
| No SSH. SSM Session Manager instead | No open port and no key files. Access is controlled by IAM | Needs outbound access to AWS |
| Servers in private subnets, behind a NAT Gateway | They need outbound access to ECR, SSM and CloudWatch, but nobody from the internet has a way in. A mistake in a security group does not expose them | NAT Gateways are the most expensive part. Production could add VPC endpoints, so traffic to AWS services does not use the NAT |
| One NAT Gateway in each zone | With a single one, a failure of its zone would also cut off the servers in the other zone, for example from the database password | Twice the price of one |
| NAT Gateways in the app stack | They cost money every hour, so they are removed together with the servers | They are created again in every demo |
| Database and cache in their own private subnets | No route to the internet, in either direction | None |
| Password in Secrets Manager, created by RDS | It never appears in the code or in the Terraform state, and it is rotated every 7 days | The app reads it for every new connection |
| The app checks the certificate of the database | Encryption alone does not prove who is on the other side | The certificate file is part of the image |
| HTTP only, open to listed addresses only | A certificate needs a domain, and the site has no login | Production: domain, ACM certificate, HTTPS and login |
| Alpine image with security updates | The first image had 13 known vulnerabilities, 2 of them critical. Now the ECR scan finds none | None noticed |

## Reliability and monitoring

| Decision | Why | Price or limit |
|---|---|---|
| JSON logs | CloudWatch can filter by field and turn log lines into metrics | Harder to read without a tool |
| Logs contain the hash and the score, not the sender or subject | Emails are private | Use the hash to find a scan in the history |
| CloudWatch Agent | EC2 does not report memory or application logs by itself | One more process on each server |
| Every process checks the database and the cache every 20 seconds | The alarm must also work at night, when nobody uses the site | A few small queries a minute |
| Give up on a dead database connection after 5 seconds | In the first failover, two requests waited 16 minutes for the old server. After the fix, the longest took 5.5 seconds | None noticed |
| p95 response time in the alarm | An average hides the slowest requests | Sensitive when there is little traffic |
| Missing data is good for 5XX and bad for healthy servers | Error metrics do not exist while there are no errors. A missing server count means that something is wrong | None |
| Keep-alive of 65 seconds in the app | Longer than the 60 seconds of the load balancer. Otherwise the app could close a connection that is about to be reused, and the user would get a 502 | None |

## Terraform

| Decision | Why | Price or limit |
|---|---|---|
| Two stacks, `base` and `app` | The database takes long to create, so it stays. The rest can be created during a demo and destroyed every day | `app` reads the outputs of `base` |
| Local state | One person works on the project | A team needs remote state with locking, for example in S3 |
| `allowed_account_ids` | Terraform refuses to run in another AWS account | None |
| Budget without credits | With credits included, the cost stays at 0 and the alert would never be sent | The budget only sends emails, it does not stop anything |

## Detector

| Decision | Why | Price or limit |
|---|---|---|
| Rules with weights, no machine learning | Every score can be explained | The weights are our judgment and were not measured on a large set of emails |
| One category alone never reaches "phishing" | Fewer false alarms: a verdict needs two kinds of evidence | An email with only one strong sign is "suspicious" |
| A valid SPF, DKIM or DMARC result does not lower the score | Attackers can pass all three on a domain they own | None |
| Only the first `Authentication-Results` header is read | The last mail server adds it on top. Lower ones could be written by the attacker | Assumes that the last server adds this header |
| A sender that was flagged before adds only 15 points | The sender address can be forged, so a real company could be marked because of a fake email | Weak signal |

## Gmail add-on

| Decision | Why | Price or limit |
|---|---|---|
| Google's signed token instead of a password | API Gateway checks it. There is no secret that can leak | Works only for people who installed the add-on |
| Lambda instead of our servers | The first version used a VPC link and returned 503, because our load balancer is public. Lambda has fewer parts and works while the servers are off | Emails up to 4 MB |
| Scans from Gmail are not saved | They are real private emails | They do not appear in the history |

More in the [add-on guide](gmail-addon.md).
