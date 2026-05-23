```
  ___ _ __ _ __ ___  _ __ ___  _   _
 / __| '__| '_ ` _ \| '_ ` _ \| | | |
| (__| |  | | | | | | | | | | | |_| |
 \___|_|  |_| |_| |_|_| |_| |_|\__, |
                               |___/
```

**A file-based CRM your AI agent can maintain.**

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Dependencies](https://img.shields.io/badge/deps-pydantic%20%2B%20pyyaml-blue.svg)
![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)
![status](https://img.shields.io/badge/status-v0.1-orange.svg)

crmmy is the smallest CRM that holds up: plain markdown records, validated by a schema, compiled into a queryable index and a zero-dependency HTML dashboard. No database, no SaaS, no login. Because the records are markdown with structured frontmatter, both you and an AI agent can keep it current, and every change is a clean git diff.

It was extracted from a working sales pipeline. The pattern generalizes to anything you'd track as deals/opportunities and the people attached to them.

## The idea: three layers

1. **Records are the source of truth.** One markdown file per deal (`deals/`) and per contact (`contacts/`). YAML frontmatter holds the structured fields; the body is free-form notes. You edit these.
2. **`state.json` is the generated index.** `build.py` parses and validates every record, reconciles the deal/contact links both ways, computes due-for-touch, and writes one JSON file. You query this, never re-scan the markdown.
3. **`dashboard.html` is the generated review surface.** A single self-contained file you open by double-clicking. Read-only: to change anything, edit a record and rebuild.

```
markdown + frontmatter  ->  Pydantic (validate)  ->  state.json + dashboard.html
      (you / your agent edit)                              (generated, read-only)
```

## Why

- **Git-diffable.** Every contact and deal is a small file. History, blame, branches, PRs all work.
- **Human and LLM editable.** No proprietary format. An agent can create a contact, bump a date, append an event, and the schema rejects malformed writes.
- **Validated.** Pydantic catches bad dates, invalid stages, missing fields, unknown keys, and dangling references at build time. Running the build is your data-integrity check.
- **Yours.** Plain files on disk. No vendor, no row limits, no export button.

## Quickstart

```bash
git clone <this repo> crmmy && cd crmmy
pip install -r requirements.txt
python -m crmmy.build example      # build the bundled example
open example/dashboard.html        # (macOS; or just double-click it)
```

To start your own: make a folder with `deals/` and `contacts/` subfolders, drop in markdown records (copy the `example/` ones), optionally add a `crmmy.config.yaml` with a `title`, then:

```bash
python -m crmmy.build path/to/your/crm
```

## Record schema

**Deal** (`deals/{slug}.md`):
```yaml
---
type: deal
company: Acme Robotics
link: https://example.com/crm/acme        # any path or URL (a docs folder, a page)
stage: top-lead        # top-lead | stage-1..4 | channel | closed-won | closed-lost
status: "pilot scoping; exec buy-in pending"
value: "30k/yr"
owner: you
champion: jane-rivera                       # contact slug
contacts: [jane-rivera]                     # contact slugs
last_contact: 2026-05-10
next_touch: 2026-05-18
next_action: "send pilot proposal"
tags: [manufacturing, warm]
---
Free-form notes go here.
```

**Contact** (`contacts/{slug}.md`):
```yaml
---
type: contact
name: Jane Rivera
email: jane@acme.example
company: Acme Robotics
role: Director of Operations
status: champion       # prospect | active | champion | customer | dormant | partner
deals: [acme-robotics]                      # deal slugs
last_contact: 2026-05-10
next_touch: 2026-05-18
source: webinar
tags: [warm]
---
Notes.
```

Dates are ISO `YYYY-MM-DD`. The schema lives in [`crmmy/models.py`](crmmy/models.py) and is **meant to be edited**: change the fields, stages, and statuses to fit your domain.

## Relationships

The slug is the filename stem (`contacts/jane-rivera.md` -> `jane-rivera`). Reference it from a deal (`contacts: [jane-rivera]`, `champion: jane-rivera`) or from a contact (`deals: [acme-robotics]`), either side. The build reconciles both directions, so you author the link once. Many-to-many is fine.

## Due for touch

Each record's `next_touch` drives the dashboard's top panel: **overdue** (`next_touch` in the past) and **due this week** (within 7 days). That's your work queue.

## Agent-maintainable

The whole point: point an AI agent at it on a loop (reading email, calendar, meeting transcripts) and let it keep the CRM current. The operating protocol an agent should follow is in [`AGENTS.md`](AGENTS.md). The validation step is the guardrail that makes autonomous writes safe.

## Status

v0.1, a pattern more than a product. It does one thing well. Fork it, edit the schema, make it yours. Issues and PRs welcome.

## License

MIT.
