# Screenshots

Taken on 2026-12-24, after the failures described in the [runbook](../runbook.md). Times in the graphs are UTC, two hours behind the times in the runbook. These dashboard pictures are from before the cache was added, so its three graphs are missing.

## Monitoring

**Traffic.** Healthy servers drops to 1 twice (server terminated, app stopped) and rises to 3 during deployments and under load. The three load tests are the peaks in Requests per minute.
![Dashboard: alarms, healthy servers, requests and responses](01-dashboard-traffic.jpg)

**Resources.** The response time peak and the red line in Database connections and errors show the blocked database.
![Dashboard: response time, CPU, memory and database](02-dashboard-resources.jpg)

**Errors.** Every error shows the server, the path and the reason.
![Dashboard: latest errors in the app log](03-dashboard-errors.jpg)

**CPU alarm.** The red mark at the bottom is the time in the ALARM state.
![CPU alarm graph](06-cpu-alarm.jpg)

**History with the cache** (2026-12-26). Orange is the old copy, shown while the database was blocked and during the failover.
![Where the history page came from](10-history-source.png)

**Database errors** (2026-12-26). In the second test there were no visitors, and the servers reported the failure by themselves.
![Database errors in three tests](11-database-errors.png)

## Infrastructure

**Healthy targets** behind the load balancer in two Availability Zones, during the scale-out to three servers.
![Target group with three healthy servers](04-healthy-targets.jpg)

**Auto Scaling activity** with the reason for every change, including the ELB health check failure.
![Auto Scaling activity history](05-auto-scaling-activity.jpg)

**Database** after the failover to eu-north-1b.
![RDS instance summary](07-database.jpg)

## Application

![Scan result of a phishing email](08-scan-result.jpg)
![Scan history with the name of the server that answered](09-history.jpg)
