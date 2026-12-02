# Self-Hosted AI GTM Lab

A lead-intake pipeline a GTM team can run on its own server. It validates inbound leads, scores them against an ICP, drafts outreach with a **local** LLM, and waits for a human to approve before anything is saved.

## Demo
A lead is posted from PowerShell, a human approves it in Slack, and the caller gets a 200.

![Demo: lead posted, approved in Slack, 200 returned](docs/demo.gif)

The AI fields show `[NEEDS REVIEW]` because Ollama isn't installed on the VPS. The fallback is doing its job.

## What it does
1. A lead is POSTed as JSON (company, industry, country, employees) to an n8n webhook.
2. A Flask service validates the fields (bad input gets a clean 400), scores the lead on industry, country and company size, and asks a local LLM for a summary, pain point and outreach line.
3. If the model is unavailable or returns invalid JSON, the AI fields come back as `[NEEDS REVIEW]` instead of failing the run.
4. n8n posts the enriched lead to Slack and waits for a human to click Approve.
5. On approval the lead is committed to a CSV. Duplicates are detected and skipped.
6. Every run is logged as one JSON line.

## Architecture

```mermaid
flowchart TD
caller["Lead source<br/>POST JSON"] --> webhook
subgraph vm["Oracle Cloud VM, Docker Compose"]
subgraph n8nbox["n8n container, port 5678"]
webhook["Webhook<br/>/webhook/lead-intake"]
process["Process (Flask)<br/>retries x3"]
approve["Slack: Send and Wait"]
commit["Commit (CSV)"]
ok["Respond to Webhook<br/>200 received"]
alert["Slack alert"]
err["Respond to Webhook1<br/>502 error"]
end
subgraph svc["gtm-service container, Flask"]
p["/process<br/>token check, validate, score"]
c["/commit<br/>dedupe, write row"]
end
vol[("gtm_data volume at /data<br/>pipeline_output.csv<br/>pipeline_runs.log")]
end
ollama["Ollama, local LLM<br/>not on the VPS, so fields become NEEDS REVIEW"]
slack["Slack channel<br/>a human clicks Approve"]
webhook --> process
process -- "X-Webhook-Token" --> p
p -. "summary, pain point, outreach line" .-> ollama
p -- "log" --> vol
process -- "success" --> approve
approve <--> slack
approve -- "approved" --> commit
commit -- "X-Webhook-Token" --> c
c -- "CSV row and log" --> vol
commit --> ok
process -- "error output" --> alert --> err
```

## Screenshots
**The n8n workflow.** Success path on top, error path below.

![n8n Lead Intake workflow](docs/01-n8n-workflow.png)

**The approval message in Slack.**

![Slack approval message with Approve button](docs/02-slack-approval.png)

**What the caller sees after approval.**

![PowerShell showing a 200 response](docs/03-powershell-200.png)

**The committed row on the server.**

![CSV output on the server](docs/04-csv-output.png)

## Stack
n8n (self-hosted), Python 3.13 + Flask, Ollama (llama3.2:3b), Docker Compose, Oracle Cloud Free Tier VM (Ubuntu 22.04, 1 GB RAM), Slack.

## Design decisions
- **Self-hosted, not SaaS.** Lead data is personal data, so I wanted it to stay on a server I control rather than pass through a SaaS vendor and an AI API. It also costs nothing to run, since the whole stack sits on Oracle's free tier.
- **Logic in a Flask service, not n8n nodes.** Scoring and validation are plain Python that can be tested and versioned in Git. n8n only orchestrates.
- **Local LLM with a fallback.** Lead data never leaves the server, and a missing model degrades the AI fields instead of breaking the pipeline.
- **Human approval before write.** Nothing reaches the CSV until someone clicks Approve in Slack. The trade-off is that the caller waits for that click, so the next fix is an early 202 reply.
- **Header token that fails closed.** Before the fix, an unset `WEBHOOK_TOKEN` and a missing header were both empty strings, so `"" == ""` let every request through. Now an unset token means every request gets a 401, and the check uses `hmac.compare_digest`.
- **Secret in an n8n credential, not typed into the node.** A header typed into the HTTP node shows in plain text on screen and in workflow exports. The token now lives in an encrypted Header Auth credential.
- **Idempotent commit.** Retries and repeat submissions can't create duplicate records.
- **Data in a Docker volume.** A rebuild once wiped the CSV and log. Both now live outside the container.

## Run it
1. Create `.env` with `WEBHOOK_TOKEN=<long random string>` and `OLLAMA_URL=<your Ollama address>`.
2. `docker compose up -d`
3. Import the workflow into n8n, add the token as a Header Auth credential, and POST a lead to `/webhook/lead-intake`.

## What broke and how I fixed it
- See [STRESS_TEST.md](W6%20Hardening%20Real%20Self-Hosting/STRESS_TEST.md): bad input, the 200-on-error gap, the token that failed open, and the rebuild that wiped data.
- My ignore rules sat in a folder called `.gitignore` instead of a file, so Git never read them and `.env` was committed to this public repo. I rotated the token, stopped tracking `.env` and turned `.gitignore` back into a real file.

## Known limitations
- HTTP only. Next step is a domain plus HTTPS.
- The public webhook has no auth of its own. The token protects Flask. Next step is Header Auth on the Webhook node.
- n8n retries even 4xx errors, and every failure comes back as a 502.
- Idempotency scans the whole CSV with no locking. At scale it would need a database.
- Ollama isn't installed on the VPS, so AI fields show `[NEEDS REVIEW]` there.
- Flask's port 5000 is published on the host. n8n reaches Flask over the Docker network, so that mapping can be removed.
- The old tokens are still in Git history. They no longer work.

## Repo layout
One folder per week of the build, each with its own notes and code.