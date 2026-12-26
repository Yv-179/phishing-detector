# Demo script

About 20 minutes. The base stack (network, database, cache, image) already exists. The app stack is created live.

## The day before

- [ ] `terraform -chdir=infra/base plan` shows no changes
- [ ] `terraform -chdir=infra/app destroy`, then `apply` once as a rehearsal, then `destroy` again
- [ ] The alarm email is confirmed
- [ ] The Gmail add-on works. If the base stack was created again, update `API_URL` (see [the guide](gmail-addon.md))
- [ ] A few prepared emails are in the demo mailbox, and no private email is visible

## 15 minutes before

- [ ] Connect to the network you will present from
- [ ] `aws login --profile phishing`
- [ ] Compare `curl https://checkip.amazonaws.com` with `allowed_cidrs` in `infra/base/terraform.tfvars`. If it changed, update it and run `terraform -chdir=infra/base apply`
- [ ] Open tabs: the repository, the CloudWatch dashboards page, EC2 target groups
- [ ] Open the site with `http://`. There is no HTTPS

## 1. Deploy (start first, it runs while you talk)

```bash
terraform -chdir=infra/app apply
```

Show the plan before you approve it. While it runs, explain the architecture diagram in the README and why there are two stacks.

The command ends only when both servers pass the health check, so the site is ready when it returns. It took 4.5 minutes in the rehearsal, and `destroy` took 1.5 minutes.

## 2. The application

1. Open the URL from the output and scan `samples/phishing_paypal.eml`. Go through the reasons.
2. Scan `samples/phishing_invoice_attachment.eml` to show the attachment check.
3. Scan `samples/clean_newsletter.eml` to show a clean result.
4. Open the history and refresh a few times. The server name at the bottom changes, the data stays the same.

## 3. The Gmail add-on

1. Open a prepared email in Gmail and click the shield icon in the side panel.
2. Click "Scan this email" and go through the result.
3. Explain what happens: Google signs a token, API Gateway checks it, and a Lambda function runs the same detector.

It does not need the app stack, so it also works while `apply` is still running.

## 4. The five monitoring questions of the assignment

| Question | Where |
|---|---|
| Are the instances healthy? | Dashboard, Healthy servers. Target group for details |
| How much CPU and memory do they use? | Dashboard, Server CPU and Server memory and disk |
| How many requests arrive? | Dashboard, Requests per minute |
| Do they succeed or fail? | Dashboard, Responses by result |
| Where are the logs? | Dashboard, Latest errors. CloudWatch Logs Insights, `/phishing-detector/app` |

New metrics need a few minutes to appear. If a graph is still empty, use the [screenshots](screenshots/README.md).

## 5. Break something

Stop the app on one server. The machine keeps running, so this shows why the ELB health check matters.

```bash
ID=$(aws autoscaling describe-auto-scaling-groups --profile phishing --auto-scaling-group-names phishing-detector --query 'AutoScalingGroups[0].Instances[0].InstanceId' --output text)
aws ssm send-command --profile phishing --instance-ids "$ID" --document-name AWS-RunShellScript --parameters 'commands=["docker stop app"]' --query Command.Status --output text
```

- Refresh the site: a few errors in the first 20 seconds, then everything works from the other server.
- Target group: one target becomes unhealthy.
- Auto Scaling, Activity: `ELB system health check failure`, then a new server. It was healthy after about 3.5 minutes in our test.
- The alarm email arrives after about 2.5 minutes. Explain why it is late.

While you wait, tell the load test story from the [runbook](runbook.md): the first conclusion was wrong, and the metrics proved it.

## 6. Clean up

```bash
terraform -chdir=infra/app destroy
```

## If something goes wrong

| Problem | Action |
|---|---|
| The site does not open | Check `http://`, then your IP in `allowed_cidrs` |
| `ExpiredToken` or "session has expired" | `aws login --profile phishing`, then run the command again |
| `apply` fails with "Access denied ... AWSServiceRoleForAutoScaling" | First use of Auto Scaling in the account. Run `apply` again |
| A server stays unhealthy | Read the log group `/phishing-detector/boot` |
