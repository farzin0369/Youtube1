# The Delegation integration for BAMO

This directory documents the staged integration of upstream `arturitu/the-delegation` into BAMO.

## Upstream

- Repository: https://github.com/arturitu/the-delegation
- Tracked branch: `main` (pinned by the Git submodule commit recorded in this repository)
- Install location: `integrations/the-delegation`
- The upstream source code is MIT-licensed. Its custom 3D models and visual assets are CC BY-NC 4.0; do not use those assets in monetized/commercial BAMO outputs without written permission from the author.

## What it is — and what it is not

The Delegation is a React + Three.js/WebGPU multi-agent workspace with a visual team editor, task board, agent inspector, action logs and human approval gates. It currently relies on Gemini API credentials (BYOK). It is an agent-team interface/runtime, not a drop-in unattended YouTube publishing engine.

## BAMO integration boundary

Keep the existing production pipeline intact:
- Daily video renderer remains HyperFrames 0.9.19 with the configured kinetic-type template.
- Existing idea bank, duplicate checks, narration, quality gates, YouTube OAuth and analytics remain authoritative until an adapter is implemented and tested.
- The Delegation is initially an orchestration / operator workspace. Do not let it bypass the existing approval and publishing gates.

Proposed team:
1. Executive Producer — creates and assigns the daily brief.
2. Researcher — discovers a topic and records reputable sources.
3. Scriptwriter — writes the hook, narration and ending.
4. Visual Director — creates a scene plan and asset prompts.
5. Production Operator — invokes the existing BAMO renderer through a narrow adapter.
6. QA Editor — checks factuality, duration, captions, audio and duplication.
7. Growth/SEO — prepares title, description, tags and hashtags.
8. Publisher — requests human approval, then invokes the existing YouTube client.
9. Analyst — reads performance data and proposes improvements.

## Staged rollout

1. Vendor the upstream repository as a Git submodule.
2. Build and lint the upstream app independently; record any browser/WebGPU limitations.
3. Add a server-side BAMO adapter with typed task/result contracts. Never expose YouTube OAuth tokens or provider secrets to browser code.
4. Start in dry-run mode: generate briefs, scripts and scene plans only.
5. Compare agent-produced plans against the current factory; add automated tests and human review.
6. Only after successful tests, allow the production adapter to call the renderer. Publishing remains disabled unless the existing explicit approval gate is satisfied.

## Credentials and cost

The upstream app documents Gemini BYOK. Keep API keys in GitHub Actions secrets or a server-side secret store; never commit them, put them in Vite client variables, or send them to the browser. A free/local model gateway can be evaluated later, but multi-provider/local Ollama support must be implemented and tested; it is not guaranteed by upstream.

## Update

Run the manual workflow **Install / update The Delegation submodule** from the Actions tab on this branch. It records the upstream commit as a Git submodule pointer. To update later, run the same workflow again.
