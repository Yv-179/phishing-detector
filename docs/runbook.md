# Runbook

What to do when something breaks. Every scenario below was caused on purpose on 2026-12-24 (6 to 8 on 2026-12-26) and measured from outside AWS with about 2 requests per second (4 in test 8).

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
| Database blocked, with the cache | 0 because of the database, the history showed the last copy | after the rule was restored | `terraform apply` |
| Database blocked, no visitors | no requests, the alarm started by itself | after the rule was restored | `terraform apply` |
| Database failover | 2 of 752 | about 1 minute | RDS Multi-AZ |
| Second failover, after the fix | 32 of 960, none longer than 6 seconds | about 20 seconds | RDS Multi-AZ |
| High load, 1,139 requests per second | 0 of 546,630 | third server after about 6 minutes | Auto Scaling |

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
- **Found later in the log:** the client gave up after 8 seconds, but on the servers the two requests stayed open for 16 minutes (`duration_ms` of 963,383 and 960,990), waiting on connections to the old primary.
- **Follow-up:** the app now gives up on dead connections after 5 seconds (`tcp_user_timeout`). Tested in 8.

## 5. High load

- **Symptoms:** Requests per minute and Server CPU rise together, then Healthy servers rises to 3. Alarm `cpu-high` after 5 minutes above 80%.
- **Action:** none, unless `cpu-high` stays on with 3 servers. Then raise `max_servers` or use a larger instance type.
- **Repeat the test:** `scripts/load_test.sh 480 300`

| Time | Event |
|---|---|
| 19:46:51 | Load starts, CPU rises to 77-86% |
| 19:50:29 | The scaling alarm starts, after 3 minutes above 60% |
| 19:50:39 | The third server starts |
| 19:52:41 | The third server is healthy. CPU drops to 73% although traffic grows |

We needed three attempts, and the first conclusion was wrong:

| Attempt | Requests per second | CPU | Server response (median) | Third server |
|---|---|---|---|---|
| 1 process, 100 connections | 450 | up to 52% | 16-34 ms | no |
| 2 processes, 100 connections | 603 | up to 52% | 16-20 ms | no |
| 2 processes, 300 connections | 1,139 | up to 86% | not measured | yes |

- **First conclusion:** one Python process cannot use both CPU cores, so the 60% target is out of reach. A local test showed that one process stops at about 65% of two cores, so we moved to two processes.
- **What the second attempt showed:** CPU stopped at the same level. The servers answered in 17 ms, but a request took 154 ms because of the distance to the region. With 100 connections, the computer that sent the load was the limit, not the servers.
- **Lesson:** before blaming the servers, compare the response time measured by the load balancer with the time measured by the client.
- Two processes are still better: at about 590 requests per second the median server response was 17 ms instead of 29 ms.

## 6. The database is unreachable, with the cache

The same failure as in 3, after ElastiCache was added. The rule was removed for 8.5 minutes and the app was restarted on each server, because open connections are not cut.

| | Without the cache (3) | With the cache |
|---|---|---|
| `/history` | 503 | 200 with the last copy, in 32 of 32 requests |
| What the user sees | An error | The list, its time, and a note that the database is unavailable |
| Opening a single scan | 503 | 503, only the list is copied |

- **Side effect of the test:** 5 requests got a 502 while the app restarted. This was the restart, not the database.
- **Found:** every request for the old copy took 3.2 seconds, because it first waited for the database again. The alarm `slow-responses` started.
- **Fixed:** after one failure, each process shows the old copy at once and asks the database again only after 10 seconds.

![Where the history page came from](screenshots/10-history-source.png)

## 7. The database is unreachable and nobody uses the site

The database alarm counts errors in the app log. At first only requests of visitors wrote them, so the alarm depended on traffic:

| Situation | What the alarm did |
|---|---|
| The failure starts without visitors | Nothing to count, so it would not start |
| Visitors leave during the failure (2026-12-24) | It returned to OK while the database was still down |
| Visitors leave during the failure (2026-12-26, first test) | It stayed on, but only because CloudWatch had no new data |

- **Fixed:** every process checks the database and the cache every 20 seconds and logs a failure.
- **Test:** the database was blocked for 6 minutes without a single request.
- **Result:** the alarm started after 2 minutes and 22 seconds, and stayed on until the database was back.
- **Threshold:** 5 errors in a minute instead of 3. Four processes check at the same moment, so one short failure does not start the alarm.

![Database errors in the three tests](screenshots/11-database-errors.png)

## 8. Database failover, again

Repeats 4 with the 5 second limit for dead connections. Half of the 960 requests opened a single scan, which always reads the database.

| | First failover | Second failover |
|---|---|---|
| Longest request on the servers | 16 minutes | 5.5 seconds |
| Opening a single scan | not measured | 503 for 17 seconds, 32 of 480 requests |
| `/history` | 2 requests hung | 480 of 480 answered, 27 with the old copy |
| Alarm | none | `database-errors` after about 1.5 minutes, back to OK a minute later |

- **Zones:** the primary moved back from `eu-north-1b` to `eu-north-1a`. RDS showed the new zone only a few minutes later.
- **Why it is better:** the operating system closes a connection to the old primary after 5 seconds without an answer, and the pool opens a new one.
- **The numbers are not a direct comparison:** the second test sent more requests that need the database, so it also saw more errors.

## Known limits of the monitoring

- **Scaling is slow by design.** A new server helped only 6 minutes after the load started. Short peaks must be handled by the servers that already run.
- **Alarms are late.** The email arrived 2.5 to 3 minutes after the failure, when the replacement server was almost ready. The load balancer publishes metrics once a minute, and CloudWatch needs time to evaluate them.
- **An alarm can stay on after the problem is over.** The load balancer sends no 5XX data while there are no errors, so these alarms kept the last state for about 6 minutes. The database and cache alarms do not have this problem, because the servers check both every 20 seconds.
- **After the app stack is created, 9 emails with `OK` arrive.** This is the first state of each alarm, not a failure.
