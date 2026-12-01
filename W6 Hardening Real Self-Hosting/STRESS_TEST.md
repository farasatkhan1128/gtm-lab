\# Week 6 stress test: live VPS (Oracle Cloud Free Tier)



| Attack | Before | After |

|---|---|---|

| No or wrong token to Flask | 401 | 401 |

| Broken JSON to Flask | 400 | 400 |

| Broken JSON to public URL | 422 (n8n) | 422 |

| Missing fields to Flask | 500 (KeyError) | 400, clear message |

| Missing fields to public URL | 200, empty body | 502, JSON error |

| Duplicate lead | n/a | logged "duplicate", one CSV row |

| Container rebuilt | CSV and log wiped | persisted in Docker volume `gtm\_data` |



\## Known limitations

\- HTTP only (`N8N\_SECURE\_COOKIE=false`). Next step: domain + Caddy for HTTPS.

\- The public n8n webhook has no auth of its own. The header token protects Flask only. Slack approval gates writes. Next step: Header Auth on the Webhook node.

\- No Ollama on the VPS, so AI fields return `\[NEEDS REVIEW]` (graceful degradation).

\- The error branch returns 502 for every failure, including bad input. It does not pass Flask's status through.

\- Idempotency scans the whole CSV and has no locking. It would need a database at scale.

\- 1 GB RAM server, running on swap.

