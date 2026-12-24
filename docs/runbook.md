# Runbook

What to do when something breaks. Every scenario below was caused on purpose on 2026-12-24 and measured from outside AWS with about 2 requests per second.

## Where to look first

1. **Dashboard** (`terraform -chdir=infra/app output dashboard_url`): which graph changed first?
2. **Who returned the error?**
   - 5XX from the load balancer (502, 503, 504): no valid answer from the servers. Check the target group.
   - 5XX from the app: the server answered with an error. Check the app log.
3. **Logs** in CloudWatch: `/phishing-detector/app` for requests and errors, `/phishing-detector/boot` when a new server does not become healthy.

Find the errors in CloudWatch Logs Insights:

```
filter level = "ERROR"
| fields @timestamp, server, event, path, status, reason, trace_id
| sort @timestamp desc
```

Open a shell on a server (no SSH, needs the Session Manager plugin):

```bash
aws ssm start-session --profile phishing --target INSTANCE_ID
```

## Results

| Failure | Failed requests | Back to normal | Repaired by |
|---|---|---|---|
| Server terminated | 9 of 642 | about 3 minutes | Auto Scaling |
| App stopped on one server | 13 of 699 | about 3.5 minutes | Auto Scaling |
| Database blocked | history only, scanning worked | after the rule was restored | `terraform apply` |
| Database failover | 2 of 752 | about 1 minute | RDS Multi-AZ |
| Load, 450 requests per second | 0 of 188,894 | not needed | see below |

## 1. A server is terminated

- **Symptoms:** a few 502 errors, Healthy servers drops to 1, alarm `healthy-servers-low`.
- **Cause in the Auto Scaling activity:** `EC2 health check indicating it has been terminated or stopped`.
- **What happens:** the load balancer stops using the server within about 20 seconds. Auto Scaling starts a new one.
- **Action:** none. If the new server stays unhealthy, read the boot log.
- **Note:** the database was being converted to Multi-AZ at the same time. The failures happened right after the termination, so they are attributed to the server.

## 2. The app stops while the server keeps running

- **Symptoms:** the same as above.
- **Cause in the Auto Scaling activity:** `ELB system health check failure`.
- **What happens:** the server is replaced because `health_check_type` is `ELB`. With the default (`EC2`) the machine looks fine and would never be replaced.
- **Action:** none. If it repeats, look for the reason in the app log.

## 3. The database is unreachable

- **Symptoms:** `/history` returns 503, `/health` returns 200, scans work but show "not saved". Alarms `database-errors`, `app-errors-5xx` and `slow-responses`.
- **Check:** RDS status, then the security group rules of the database.
- **Action:** `terraform -chdir=infra/base plan` shows any rule that was changed by hand. `apply` restores it. The app reconnects by itself.
- **Lessons:**
  - Removing the security group rule did not cut open connections. The site worked until the app was restarted. A network change can cause a failure long after it was made.
  - Servers were not replaced, because `/health` does not check the database.
- **Note:** the measuring computer lost its internet connection from 18:45 to 18:47. Requests from that time did not reach the load balancer and are not counted.

## 4. Database failover

Started with "Reboot with failover". The primary moved from `eu-north-1a` to `eu-north-1b`, and all saved scans were kept.

- **Symptoms:** two history requests hung for 8 seconds. No alarm.
- **What happens:** RDS points the same DNS name to the standby. The app opens new connections to it.
- **Action:** none.
- **Follow-up:** the app now gives up on dead connections after 5 seconds (`tcp_user_timeout`).

## 5. High load

- **Symptoms:** CPU stopped at 52% and the third server did not start, although the load was high.
- **Cause:** the app ran as one Python process, which mostly uses one of the two CPU cores. The average could hardly reach the 60% scaling target.
- **Follow-up:** the app now runs two processes, one per core.
- **Repeat the test:** `scripts/load_test.sh 420 100`

## Known limits of the monitoring

- **Alarms are late.** The email arrived 2.5 to 3 minutes after the failure, when the replacement server was almost ready. The load balancer publishes metrics once a minute, and CloudWatch needs time to evaluate them.
- **The database alarm depends on traffic.** It counts errors in the log, so without requests it returns to OK while the database is still down. A scheduled check of `/ready` would fix this.
- **After the app stack is created, 8 emails with `OK` arrive.** This is the first state of each alarm, not a failure.
