# Publishing Checklist

Nothing here has been published. This file is the pre-publication checklist
for when Aaron decides to ship it.

## Before publishing

- [x] **Decide the name.** Resolved 2026-12-08: the project is named
      **TraceDeck**. The original working name, "AgentLens," was rated
      AVOID for publication (multiple live projects already use it,
      including one with the same "flight recorder for AI agents"
      framing). TraceDeck was the fully
      clear top pick from that screen, and Aaron authorized the rename.
      Suggested repository name: `tracedeck`. A deeper trademark and
      domain check is still worth running before publication.
- [ ] Capture real screenshots of the running app (dashboard, session
      detail with the workflow graph, Time Machine, heatmap) and add
      them to README.md, which currently describes the app in text
      only; no screenshots are included yet.
- [ ] Record a short demo GIF or video: load demo data, open the loop-bot
      session, show the Investigator findings and the Time Machine scrub.
- [ ] Confirm the README quickstart works from a clean clone.
- [ ] Run the full test suite one more time on the publication commit.

## Suggested repository description

> A flight recorder for AI agents: record observable execution events,
> replay sessions step by step, detect loops and waste, and get an
> evidence-labeled incident investigation. Local-first, SQLite, no API
> keys, one-click simulated demo.

(Repository name: `tracedeck`.)

## Suggested GitHub topics

`ai-agents`, `observability`, `debugging`, `llm`, `agent-framework`,
`tracing`, `sqlite`, `flask`, `developer-tools`, `incident-response`

## Notes

- The repository is MIT licensed (LICENSE).
- Demo data is simulated and labeled; say so in the repo description and
  the release notes so nobody mistakes screenshots for production data.
- MCP and OpenTelemetry ingestion are roadmap items, not shipped features.
  Do not add topics or description claims for them until they exist.
