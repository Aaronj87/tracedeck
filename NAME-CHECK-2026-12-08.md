# Name Check: "AgentLens"
Date: 2026-12-08
Screening only. Nothing was renamed and nothing was published. The project is
built under the AgentLens working name, per Aaron's brief.

## Verdict: AVOID for publication (fine as a local working name)

"AgentLens" is one of the most crowded names in this exact niche. Multiple
independent projects already publish under it, including one that uses the
same "flight recorder for AI agents" framing. Publishing Aaron's project
under this name would bury it in search results and invite direct confusion
with an existing product that has a cloud offering, PyPI and npm packages,
and MCP tooling.

This is a web screen, not certified legal clearance. A CLEAR verdict below
means "nothing found in this screen," not a legal guarantee.

## Exact-name conflicts found

| Conflict | Detail |
|---|---|
| agentkitai/agentlens (GitHub) | "Open-source observability for AI agents, with a tamper-evident audit trail." Describes itself verbatim as "a flight recorder for AI agents." Has a cloud product (app.agentlens.ai), Docker images, 22 MCP tools, PyPI package `agentlensai`, npm packages `@agentkitai/agentlens-server` and `@agentkitai/agentlens-cli`. This is the blocking conflict: same name, same niche, same framing. |
| Senthilsivam41/agentlens (GitHub) | "Enterprise-grade, open-source observability platform for LangGraph and CrewAI agentic AI workflows," with a PyPI package named `agentlens`. |
| tranhoangtu-it/agentlens (GitHub) | "Self-hosted AI agent observability with tool-call tracing and decision tree visualization." Markets an `agentlens-observe` package for Python, TypeScript, and .NET. |
| dreadnode/agent-lens (GitHub) | "AgentLens," a research harness for multi-session agent trajectories (Claude Code and Codex), from a known security research org. |
| @gengwg/agentlens (npm) | Local observability for coding-agent harnesses (Claude Code, Cursor, Codex, and others), with an investigator agent. Actively published, version 0.13.x. |

Also note: "Lens" names are a pattern in this portfolio already (MemoryLens
was itself renamed to MemVitals for the same reason). AgentLens repeats the
pattern and the problem.

## Adjacent names checked and also taken (do not use)

| Name | Status |
|---|---|
| AgentBlackBox / agentblackbox | AVOID. Multiple projects and PyPI packages (agentblackbox, agent-blackbox, agent-blackbox-cli), several using the exact "flight recorder for AI agents" line. |
| AgentAutopsy | AVOID. PyPI package `agentautopsy`, a GitHub Action, and at least two separate web apps. |
| AgentTape | AVOID. Live product with docs site (agenttape.mithran.app), recording and replay for agents. |
| FlightRecorder (as a name) | AVOID. PyPI packages flightrecorder-ai, ai-flight-recorder, flightrec, plus GitHub projects; the phrase is generic in this niche. |
| Agent VCR / AgentRewind / TapeDeck | AVOID. All live PyPI projects in agent recording and replay. |

## Screened alternatives for Aaron to consider

Each was checked with the same web searches (exact name plus AI, agent,
software, GitHub, PyPI terms). None returned an exact-name product, company,
GitHub project, or package in this niche in this screen.

| Name | Note | Verdict |
|---|---|---|
| TraceDeck | "Deck" as in the flight deck: the console you review the flight from. Nothing found under the exact name in agent tooling. My top pick of these four: short, brandable, no collision with the recorder crowd. | CLEAR in this screen |
| RunLens | Short and clear, but repeats the "Lens" pattern that already caused one rename in this portfolio. Nothing found in this screen. | CLEAR in this screen, pattern caveat |
| ReplayDeck | Descriptive of the Time Machine playback. Nothing found in this screen. Slightly narrower: names one feature rather than the whole platform. | CLEAR in this screen |
| CockpitTrace | Flight framing without the saturated "recorder" and "black box" words. Nothing found in this screen. | CLEAR in this screen |

Recommendation: keep building under the AgentLens working name locally, but
pick a publication name before anything goes public. TraceDeck is the
strongest of the screened alternatives. Any final pick should get a deeper
trademark and domain check before publication; this screen is not that.

## Decision (2026-12-08)

Aaron authorized picking the best safe name that fits the project, and
the project was renamed from "AgentLens" to **TraceDeck** on 2026-12-08.
TraceDeck was the fully CLEAR top pick of the screen above. The folder,
Python package, SDK module, environment variables (TRACEDECK_DB,
TRACEDECK_URL, TRACEDECK_AI_*), export filenames, and all live branding
now use TraceDeck; "AgentLens" survives only in this file, RESEARCH.md,
and the README/PUBLISHING name notes as history.
