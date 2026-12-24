# Gmail add-on

Scans the open email from the Gmail side panel. The code is in [gmail-addon/](../gmail-addon/Code.gs).

```mermaid
flowchart LR
    gmail["Gmail add-on<br/>Google Apps Script"] -->|"HTTPS + token signed by Google"| api["API Gateway<br/>checks the token"]
    api -->|VPC link| alb["Load balancer"]
    alb --> servers["Servers<br/>POST /api/scan"]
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
| Links in the report are written as `hxxp` with `[.]` | Nobody can click a phishing link inside the report |

## Set it up

1. Create a project at https://script.google.com and copy `Code.gs` into it.
2. In Project Settings turn on "Show appsscript.json", then copy `appsscript.json`.
3. Run the function `printAudience` once and approve the access. Copy the printed line into `infra/base/terraform.tfvars`.
4. Apply the base stack, then the app stack.
5. In Project Settings add the script property `API_URL` with the value of `terraform -chdir=infra/base output -raw gmail_api_url`.
6. Choose Deploy, Test deployments, Install. Reload Gmail and open an email.

A test deployment works only for the owner of the script. Publishing it for others needs a review by Google.

## Limits

- Emails up to 5 MB.
- Google stops an add-on after 30 seconds.
- The address of the API changes when the base stack is destroyed and created again. Then update `API_URL`.
