# The Delegation integration for BAMO

## Upstream snapshot

- Repository: https://github.com/arturitu/the-delegation
- Integrated as a Git submodule at `integrations/the-delegation`.
- Pinned upstream revision: `16c97c43d1c32fae797ace4ed8058157e1126c96`.
- The submodule tracks upstream `main`; updates are pinned by commits in this repository.
- Source code is MIT-licensed. The custom 3D office and character assets are CC BY-NC 4.0; do not use those assets in monetized/commercial BAMO outputs without written permission.

## What upstream actually provides

The upstream README describes a no-code 3D playground for agentic AI systems:
- React Flow team editor with six predefined team templates.
- Gemini-powered per-agent chat/tool orchestration.
- Multimodal text, image, music and video generation through Gemini model integrations.
- Human-in-the-loop review, logs, token/cost tracking, and a Three.js WebGPU office simulation.
- The app requires Gemini BYOK. Its current source also sets `process.env.GEMINI_API_KEY` through Vite's client-side define, so never place a production secret in a public browser build.

The upstream UI declares `MAX_AGENTS = 5`; it is not a ready-made 11-agent unattended YouTube factory, and it does not expose a server-side BAMO production API. Treat it as the visual team workspace, not as the production runtime.

## BAMO production architecture

The production workflow is implemented server-side in this repository:
- Team definition: `config/bamo_delegation_team.json` (11 specialist roles).
- Runner: `scripts/bamo_delegation_factory.py`.
- Saved-package renderer: `scripts/bamo_render_delegation_artifact.py` (renders without repeating LLM calls).
- Existing renderer: HyperFrames 0.9.19 via `scripts/bamo_hyperframes_factory.py`; agent scene prompts guide NASA/Wikimedia visual searches, and agent caption cues become timed visual callouts while the full narration caption track is retained.
- Existing idea bank and metadata builder: `scripts/bamo_brain.py`.
- Existing provider chain: `app/llm_provider.py` (Groq, OpenAI-compatible gateway, authenticated Pollinations when a secret key is configured, and opt-in Ollama fallback). The current preview workflow uses local Qwen 2.5 7B on GitHub Actions when no hosted provider is configured.
- Existing YouTube uploader: `app/youtube_client.py`.

The 11 logical roles are Executive Producer, Research & Fact Checker, Scriptwriter, Audience Strategist, Visual Director, Scene Planner, Caption Editor, SEO/Growth Strategist, Duplicate & Quality Gate, Publisher, and Learning Analyst. Some roles are deterministic Python gates rather than separate LLM calls. The upstream visual UI's five-agent limit is not a limit on the server-side pipeline.

## Safety and publishing

- Default operation is preview-only; the factory does not upload unless `--publish` is explicitly passed.
- Publishing additionally requires `BAMO_PRODUCTION_VISUALS_APPROVED=true`, a passing QA/duplicate gate, and verifiable HTTP(S) source URLs.
- The Research & Fact Checker receives source excerpts retrieved through Wikipedia's public API when the idea bank contains only generic source descriptions. These are secondary source leads, not primary-source verification; high-stakes or disputed claims still require human source review. Generic references alone are never treated as verifiable URLs.
- YouTube OAuth and LLM keys stay in GitHub Actions secrets/server-side environment variables. Never send them to the Delegation browser UI.
- The Learning Analyst reports local production history only; real views, retention, CTR and subscriber analytics require a separately authorized YouTube Analytics scope/integration.

## CI and updates

- `.github/workflows/install_the_delegation.yml` installs or updates the upstream submodule and records its commit pointer.
- `.github/workflows/bamo_delegation_ci.yml` runs Python regression tests and checks the upstream TypeScript/build.
- The current branch is `feat/bamo-delegation-agent-workspace`; merge only after all checks pass and a real render preview has been reviewed.
