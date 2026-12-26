# Phishing Detector

[![Checks](https://github.com/Yv-179/phishing-detector/actions/workflows/checks.yml/badge.svg)](https://github.com/Yv-179/phishing-detector/actions/workflows/checks.yml)

A web application that scans an email for signs of phishing and explains its risk score. It runs on AWS on two servers in two Availability Zones, is created with Terraform and is monitored with CloudWatch.

| Document | Content |
|---|---|
| [Decisions](docs/decisions.md) | Why it is built this way, and what production would do differently |
| [Runbook](docs/runbook.md) | Failures we caused on purpose, how they looked and how they were repaired |
| [Gmail add-on](docs/gmail-addon.md) | Scan an email from inside Gmail: how it works and how to set it up |
| [Demo script](docs/demo-script.md) | The live demo, step by step |
| [Screenshots](docs/screenshots/README.md) | Dashboard, servers, alarms and the app |

## Architecture

```mermaid
flowchart TB
    user["Browser<br/>allowed addresses only"]

    subgraph vpc["VPC, eu-north-1"]
        alb["Application Load Balancer<br/>port 80"]
        subgraph servers["Auto Scaling Group"]
            ec2a["EC2 t4g.micro<br/>private subnet, zone a"]
            ec2b["EC2 t4g.micro<br/>private subnet, zone b"]
        end
        nat["NAT Gateways<br/>one in each zone, outbound only"]
        subgraph private["Database subnets, no internet route"]
            db[("RDS PostgreSQL<br/>primary")]
            standby[("RDS standby<br/>other zone")]
            cache[("ElastiCache Valkey<br/>copy of the history")]
        end
    end

    gmail["Gmail add-on"]
    api["API Gateway<br/>checks the Google token"]
    fn["Lambda<br/>same detector"]

    ecr["ECR<br/>container image"]
    secret["Secrets Manager<br/>database password"]
    cw["CloudWatch<br/>logs, metrics, dashboard, alarms"]
    sns["SNS<br/>email"]

    user -->|HTTP| alb
    alb -->|port 8000| ec2a
    alb -->|port 8000| ec2b
    ec2a -->|port 5432, TLS| db
    ec2b -->|port 5432, TLS| db
    db -.->|replication| standby
    servers -->|port 6379, TLS| cache
    servers -.-> nat
    nat -.-> ecr
    nat -.-> secret
    nat -.->|CloudWatch Agent| cw
    cw --> sns
    gmail -->|HTTPS| api --> fn
    fn -.-> cw
```

- **Load balancer:** sends requests only to servers that pass the `/health` check.
- **Servers:** run the app in a container. They are replaced automatically when they fail, and a third one starts when the average CPU passes 60%.
- **Database:** keeps the scan history. Both servers read the same data.
- **Cache:** keeps a copy of the history page. The page still opens when the database is down, and opens without the cache too.
- **Gmail add-on:** scans the open email through its own small API. It does not touch the servers or the database, and saves nothing.
- **Access:** only the load balancer can reach the servers, and only the servers can reach the database and the cache. The servers have no public address and go out through a NAT Gateway. There is no SSH, shell access goes through SSM Session Manager.

## What it detects

| Category | Examples | Maximum |
|---|---|---|
| Links | IP address, uncommon domain ending, link shortener, text that hides the real target | 45 |
| Sender | Lookalike domain, different Reply-To, failed SPF, DKIM or DMARC | 45 |
| Attachments | Programs, double extensions, macros, files that hide their real type | 45 |
| Wording | Urgency, threats, requests for passwords, in English and Hebrew | 25 |
| History | The same sender was already flagged as phishing | 15 |

Every indicator has a weight, listed in [detector/scoring.py](detector/scoring.py), and counts once. A score of 30 is suspicious and 60 is phishing. One category alone never reaches 60.

Links are never opened and attachments are never run. The email body is not saved.

## Run locally

Needs Docker.

```bash
cp .env.example .env   # then set DB_PASSWORD to any local password
docker compose up --build
```

Open http://127.0.0.1:8000 and upload a file from `samples/`.

| Path | Purpose |
|---|---|
| `/` | Upload an email |
| `/history` | Latest scans |
| `/health` | Is the server alive? Does not check the database |
| `/ready` | Can the server reach the database? |

The scanner also works from the command line, with Python 3.12 or newer and no installation:

```bash
python3 cli.py scan samples/phishing_paypal.eml
python3 cli.py history
```

Run all tests, including those that need a real PostgreSQL and a real cache:

```bash
docker compose run --build --rm tests
```

GitHub runs the same tests on every push, together with Ruff, ShellCheck and `terraform validate`.

## Deploy to AWS

Needs Docker, Terraform 1.10 or newer and AWS CLI 2.32 or newer.

**1. Sign in**

```bash
aws login --profile phishing
```

**2. Create the base stack:** network, database, cache, image registry, budget and alert topic. The database takes several minutes.

```bash
cp infra/base/example.tfvars infra/base/terraform.tfvars   # then fill in your values
terraform -chdir=infra/base init
terraform -chdir=infra/base apply
```

Confirm the subscription in the email from AWS Notifications, otherwise no alarm is delivered.

The Gmail add-on is optional and needs a few steps in Google. See [its guide](docs/gmail-addon.md).

**3. Build and push the image**

```bash
./scripts/push_image.sh
```

**4. Create the app stack:** load balancer, NAT Gateways, servers, dashboard and alarms.

```bash
terraform -chdir=infra/app init
terraform -chdir=infra/app apply
```

The command ends when both servers are healthy, and prints the address of the site and the dashboard. In an account that never used Auto Scaling, the first run can fail with `Access denied ... AWSServiceRoleForAutoScaling`. Run it again.

**Deploy a new version:** commit, run `./scripts/push_image.sh`, then `apply` the app stack. The servers are replaced one at a time.

**Go back to an earlier version:** put its tag in `infra/app/image.auto.tfvars` and `apply`.

## Monitoring

| Question | Answer |
|---|---|
| Are the servers healthy? | Dashboard, Healthy servers. Alarm below 2 |
| How much CPU and memory do they use? | Dashboard, Server CPU and Server memory and disk |
| How many requests arrive? | Dashboard, Requests per minute |
| Do requests succeed? | Dashboard, Responses by result. Separate alarms for errors from the app and from the load balancer |
| Are the database and the cache reachable? | The servers check every 20 seconds. Alarms `database-errors` and `cache-errors` |
| Where are the logs? | CloudWatch log groups `/phishing-detector/app` and `/phishing-detector/boot` |

![Dashboard after the failure tests](docs/screenshots/01-dashboard-traffic.jpg)

## Cost

About $4.9 per day while everything runs, covered by the credits of the AWS Free plan. Prices are for eu-north-1.

| Resource | Price per hour |
|---|---|
| 2 EC2 t4g.micro | $0.017 |
| RDS db.t4g.micro, Multi-AZ | $0.033 |
| ElastiCache cache.t4g.micro, one node | $0.016 |
| 2 NAT Gateways | $0.092, plus $0.046 per GB |
| Public IPv4 addresses, 2 for the load balancer and 2 for the NAT Gateways | $0.020 |
| Load balancer | about $0.024, plus a small amount for traffic |

The NAT Gateways are almost half of the price and belong to the app stack, so they stop costing money when it is destroyed. A budget sends an email at $5, $10 and $20.

## Remove everything

Destroy the app stack first, because it uses the network of the base stack.

```bash
terraform -chdir=infra/app destroy
terraform -chdir=infra/base destroy
```

Check that nothing is left. Deleted resources can stay in this list for a while:

```bash
aws resourcegroupstaggingapi get-resources --profile phishing --region eu-north-1 --tag-filters Key=Project,Values=phishing-detector --query 'ResourceTagMappingList[].ResourceARN'
```

## Repository

| Folder | Content |
|---|---|
| `detector/` | The detection rules and the score, standard library only |
| `app/` | FastAPI application, database, cache and logs |
| `gmail-addon/`, `gmail_api/` | The Gmail add-on and its Lambda function |
| `infra/base/`, `infra/app/` | Terraform |
| `scripts/` | Push an image, send load |
| `tests/`, `samples/` | Tests and sample emails |
