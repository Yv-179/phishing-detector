# Gmail add-on

Scans the open email from the Gmail side panel. The code is in [gmail-addon/](../gmail-addon/Code.gs).

```mermaid
flowchart LR
    gmail["Gmail add-on<br/>Google Apps Script"] -->|"HTTPS + token signed by Google"| api["API Gateway<br/>checks the token"]
    api --> fn["Lambda<br/>same detector as the website"]
    fn --> log["CloudWatch<br/>hash and score only"]
```

## Why it is built this way

| Decision | Why |
|---|---|
| Nothing is sent until the user clicks | Opening an email only shows a button |
| Scans from Gmail are not saved | These are real private emails. The history page has no login |
| Access to the open email only | The add-on asks for `gmail.addons.current.message.readonly`, not for the whole mailbox |
| Token signed by Google, no shared password | API Gateway checks the signature, the expiry and that the token was made for this add-on |
| API Gateway in front | Google needs HTTPS, and we have no domain for a certificate. It also limits the request rate |
| Only `POST /api/scan` is open | The website stays limited to the listed addresses |
| Lambda and not the servers | See below. It also works while the servers are turned off, and costs almost nothing |
| The function can only write its own log | It has no access to the database or to any secret |
| Links in the report are written as `hxxp` with `[.]` | Nobody can click a phishing link inside the report |

## What did not work first

The first version sent requests from API Gateway through a VPC link to the load balancer of the website. Google's token was accepted, but every scan returned 503.

- **What we saw:** the VPC link was available, and the request never appeared in the log of the servers. So it was lost between API Gateway and the load balancer.
- **Most likely cause:** our load balancer is public, so its name leads to public addresses. A VPC link has only private addresses and cannot reach them. The AWS guides use an internal load balancer.
- **Options:** a second, internal load balancer for about $0.6 per day, or a Lambda function. We chose Lambda: fewer parts, and no network path into the VPC.

## Set it up

1. Create a project at https://script.google.com and copy `Code.gs` into it.
2. In Project Settings turn on "Show appsscript.json", then copy `appsscript.json`.
3. Run the function `printAudience` once and approve the access. Copy the printed line into `infra/base/terraform.tfvars`.
4. Apply the base stack.
5. In Project Settings add the script property `API_URL` with the value of `terraform -chdir=infra/base output -raw gmail_api_url`.
6. Choose Deploy, Test deployments, Install. Reload Gmail and open an email.

A test deployment works only for the owner of the script. Publishing it for others needs a review by Google.

## Limits

- Emails up to 4 MB, because Lambda accepts requests up to 6 MB after encoding.
- Google stops an add-on after 30 seconds.
- The address of the API changes when the base stack is destroyed and created again. Then update `API_URL`.
