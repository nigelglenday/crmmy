# AGENTS.md

Operating guide for an AI agent maintaining a crmmy instance. crmmy is designed so an agent on a loop (reading email, calendar, meeting transcripts, chat) can keep the CRM current. This is the protocol.

## Model

- **Records** (`deals/*.md`, `contacts/*.md`) are the source of truth. You edit these.
- **`state.json`** is the generated index. You read this to answer questions ("who is overdue?"). Never edit it.
- **`dashboard.html`** is generated. Never edit it.
- A slug is a filename stem (`contacts/jane-rivera.md` -> `jane-rivera`).

## Reading

To answer "who is due for a touch", read `state.json` and filter deals where `overdue` or `due_soon` is true and `stage` is not `closed-won` / `closed-lost`. Each record carries precomputed `overdue`, `due_soon`, `days_since_contact`, and reconciled links.

## Updating (the loop)

When a signal (email, calendar event, transcript) involves a known contact or deal, match it by email / name / company against `state.json`, then:

1. **Find or create the record.** `contacts/{slug}.md` or `deals/{slug}.md`. New and clearly relevant? Create it with minimum frontmatter (`type`, and `name` or `company`; for contacts a `status`).
2. **Update frontmatter:**
   - `last_contact:` -> the interaction date (ISO `YYYY-MM-DD`).
   - `next_touch:` -> set or clear based on what was agreed. Clearing removes it from the due list.
   - `status:` / `stage:` -> bump if it changed.
   - `next_action:` -> the actual next step.
   - Add a line to the markdown body for any substantive note.
3. **Append an event** to `activity.jsonl` (one JSON object per line):
   ```
   {"ts":"2026-05-22T14:00:00Z","entity":"deals/acme-robotics","event":"touched","from":null,"to":null,"note":"Jane replied; pilot proposal requested"}
   ```
   `event` in: `touched | stage_change | status_change | note | created`.
4. **Rebuild:** `python -m crmmy.build <root>` (once per pass, not per edit).
5. **If the build fails**, your write was malformed; the error names the file and field. Fix the markdown and rebuild. The validation is the guardrail; trust it.

## Guardrails

- **Never edit `state.json` or `dashboard.html`.** They are generated.
- **Don't invent data.** Unknown date or status -> leave it blank. Blank `next_touch` just means "not scheduled".
- **Don't restructure.** Update records and append events. Don't rename fields or change the schema unless explicitly asked.
- **Due means due, not "send".** The CRM surfaces who is due; whether and how to reach out is a separate judgment. If your environment drafts outreach, draft value, and follow your own send/approval rules.
- **Discretion.** Records may hold sensitive context. Keep it in the record; do not surface it inappropriately in reminders or drafts.
- **Verify before asserting.** A record is a point-in-time note. Confirm a fact is current before acting on it.

## One-pass summary

Read `state.json` -> update the records the day's signals touch -> append events to `activity.jsonl` -> `python -m crmmy.build <root>` -> surface the due list wherever your human looks.
