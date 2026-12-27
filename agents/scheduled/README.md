# Scheduled agents

Edit a job's `AGENT.md` for behaviour and [catalog.json](catalog.json) for its title, schedule, timing mode and enabled state. The stable `slug` links them. The reviewed version on `main` is the source of truth. ChatGPT holds the deployed copy, private account context, approvals and run history.

For automatic updates after a merge, use the [sync agent](../scheduled-sync/AGENT.md). The live account controls whether a job runs. For a manual preview or update, use the [AI install and update guide](SYNC.md). To preview a change, ask an agent with access to both accounts

> Follow agents/scheduled/SYNC.md on main in niobium-nz/Niobium.AI.Agents. Preview the changes for review-email against my existing task. Report the commit and changed fields. Leave the account unchanged.

## Recurring ChatGPT jobs

All nine were paused at import. Times are in Pacific/Auckland. Flexible times are scheduling targets. A watch checks a condition and can stay quiet.

| Source | Schedule at import | Required access |
| --- | --- | --- |
| [Email review](review-email/AGENT.md) | Daily 19:00 exact | Gmail and Outlook, read only. Sender and writing preferences |
| [Advertising health](advertising-health/AGENT.md) | Daily 20:00 flexible | Google Ads MCP, Meta Ads MCP and Windsor for profile context. Read only |
| [Service recovery](service-recovery/AGENT.md) | Daily 20:00 flexible | Windsor reviews. Existing task only, limited public replies under the private grant |
| [Codex releases](codex-releases/AGENT.md) | Friday 15:00 flexible | Official OpenAI sources |
| [Creative lab](creative-lab/AGENT.md) | Friday 20:00 flexible | Google Ads MCP, Meta Ads MCP and Windsor for organic and profile data. Drafts only |
| [Local visibility](local-visibility/AGENT.md) | Friday 20:00 flexible | Windsor and public websites. Drafts only |
| [Search terms](search-terms/AGENT.md) | Friday 20:00 flexible | Google Ads MCP and Windsor for profile context. Read only |
| [Review operations](review-operations/AGENT.md) | Alternate Fridays 20:00 flexible, anchored 6 November 2026 | Windsor reviews, read only |
| [Open day](open-day/AGENT.md) | Daily 08:00 condition watch | Official event pages, notify in Chinese only on a new or materially changed event |

## Inventory only

Three paused Codex continuations depend on their original chats, environments, evidence and authority. [Delivery](delivery-continuation/AGENT.md) used an hourly watch, [deployment recovery](deployment-recovery/AGENT.md) a bounded six-occurrence watch and [project continuation](project-continuation/AGENT.md) a single wake-up. Their historical checkpoints stay private. Never replay these from the catalog.

Three finished one-shots are archived as [price check](price-check/AGENT.md), [report reminder](report-reminder/AGENT.md) and [call reminder](call-reminder/AGENT.md). Private titles, dates and identifying details remain in the original tasks.

## Contributing

1. Change the smallest relevant source. Keep each `{{private_slot}}` intact unless you also plan an explicit private migration. Keep real IDs, addresses, owner decisions, credentials, grants and account snapshots out of this public repository.
2. Update the relevant regression expectations for intentional changes to scheduling, permissions or the inventory. Check the diff for changes in scope, reporting windows and external actions.
3. Run the offline checks from the repository root with Python 3.11+ and IANA time zone data. Open a PR for review.

```sh
python3 -B agents/scheduled/sync.py check
python3 -B -m unittest discover -s agents/scheduled/tests -v
```

These sources target ChatGPT Scheduled. The [portable ecommerce kit builder](../../tools/agent-packaging/README.md) has its own packaging and installation process.
