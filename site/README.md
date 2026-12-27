# DANTE — open agentic website

A static website about DANTE with an assistant that runs in the visitor's browser, built on the
[Worldwide Agentic Web MVP spec](https://github.com/cognizant-ai-labs/agentic-web/blob/main/docs/worldwide_agentic_web_mvp_spec.md)
and the agentify-website runtime from cognizant-ai-labs/agentic-web (Apache-2.0, in `runtime/`, unchanged).

## What is here

- `index.html`, `styles.css`, `js/app.js`, `js/dante-data.js` — the page: DANTE's roles, a **simulation** of a DANTE
  run (no model is called; the steps follow DANTE's real pipeline, numbers are illustrative), a plan checker kept in
  the browser, and a list of grants and contests with sources.
- `dante_navigator.hocon` → `dante_navigator.network.json` — the agent network: `dante_navigator` (front agent) and
  `dante_critic` (judges a plan with the page's own checklist).
- `site-actions.js` — the page's operations as `website_*` tools: `get_dante_facts`, `get_funding_options`,
  `get_page_state` (reads), `run_simulation`, `save_plan` (writes the visitor can undo), `check_plan` (read, the Critic's).
  No action is irreversible.
- `bridge/bridge-actions.js` — reads shared with other agent sites (`get_dante_facts`, `get_funding_options`,
  `check_plan`), for every origin, because they return only public facts.
- `agent-manifest.json`, `links.json`, generated `agent-mcp.json`, `.well-known/`, `bridge/` files.

Network URL once hosted: `<site>/dante_navigator` (the folder with `agent-manifest.json`, then the network name).

## Run and test

```shell
node --test "tests/*.test.mjs"
node <agentify-website>/scripts/build_network.mjs dante_navigator.hocon --manifest agent-manifest.json --check
node <agentify-website>/scripts/serve_site.mjs . --port 8080
```

Visitors add their own key in **⚙ AI model settings** (Otari by default; OpenRouter's free model through
"Connect with OpenRouter" works too). The visitor's messages and this page's data go to that provider.

## Limits

- Static hosting only; `write` actions run without a dialog (they only change this page and can be undone on it).
- The network file, including instructions, is public.
- This site does not control the real DANTE, which runs on its author's PC.

Licence: GNU AGPL-3.0 for the site's own files; `runtime/` keeps its Apache-2.0 licence (`runtime/LICENSE.txt`).
