---
name: create-subagent
description: Scaffolds a new Consus AI sub-agent (folder + agent/service/tools/models/__init__), registers it in the supervisor and adds phase_messages entries. Args expected as "<agent_name> <agent_description>" where agent_name is snake_case and agent_description is the natural-language responsibility (use quotes if it has spaces).
---

# create-subagent

Scaffold a new sub-agent inside `src/<agent_name>/` and wire it into the supervisor.

## Inputs

Args string (everything after the slash command):

- `agent_name` (required, snake_case, e.g. `ventas`, `compras`, `cobranzas`).
- `agent_description` (required, natural-language description used by the supervisor to decide when to delegate). May contain spaces. If quoted, strip the quotes.

If either is missing, ask the user before doing anything.

Derive `AgentClassName` from `agent_name` by splitting on `_` and PascalCasing each segment (e.g. `poke_collection` → `PokeCollection`, `ventas` → `Ventas`).

## Steps

1. **Validate**: confirm `src/<agent_name>/` does NOT already exist. If it does, abort and tell the user.

2. **Create the agent folder and files** by reading each template in `templates/` and writing the substituted file to `src/<agent_name>/`. Always substitute these placeholders:
   - `__AGENT_NAME__` → snake_case name
   - `__AGENT_CLASS_NAME__` → PascalCase name
   - `__AGENT_DESCRIPTION__` → the description text (multi-line OK)

   Files to create (each from its corresponding template):
   - `src/<agent_name>/__init__.py` ← `templates/__init__.py.tmpl`
   - `src/<agent_name>/agent.py` ← `templates/agent.py.tmpl`
   - `src/<agent_name>/models.py` ← `templates/models.py.tmpl`
   - `src/<agent_name>/service.py` ← `templates/service.py.tmpl`
   - `src/<agent_name>/tools.py` ← `templates/tools.py.tmpl`

3. **Register in the supervisor** (`src/supervisor/agent.py`):
   - Add `from <agent_name>.agent import <agent_name>_agent` next to the existing sub-agent imports (e.g. after `from poke_collection.agent import poke_collection_agent`).
   - Append `await <agent_name>_agent(),` to the `sub_agents = [...]` list.
   - Inside the supervisor prompt's `AGENTES DISPONIBLES` block, add a bullet for the new agent: `- <agent_name>: <agent_description>` plus a short reminder to delegate. Keep the style consistent with the existing bullets (Spanish, with `DELEGA SIEMPRE` line). Do NOT rewrite the rest of the prompt.

4. **Add phase messages** (`src/core/phase_messages.py`):
   - Add `"transfer_to_<agent_name>": "Trabajando con <agent_name>…",` to `_HANDOFF_PHRASES`. Pick a phrase that fits the description (in Spanish, ending with `…`); if unsure, ask the user for the phrase.
   - Leave `_TOOL_PHRASES` alone — the new agent has no tools yet. Mention to the user that they should add `(<agent_name>, <tool_name>)` entries here once they implement tools.

5. **Report back** — concise: list the files created, the two files patched, and remind the user to:
   - Implement real logic in `service.py` / `tools.py`.
   - Wire any new config (base_url, api_key) into `src/core/config.py` if the sub-agent talks to an external service.
   - Add tool phrases to `phase_messages.py` once tools exist.

## Rules

- Use the `Read` tool on each template file before writing — never inline template contents from memory.
- Use `Edit` (not `Write`) on `supervisor/agent.py` and `phase_messages.py` so you only touch the affected lines.
- Do NOT modify any other files.
- Do NOT add comments to the generated files beyond what the templates already contain.
- Use the user's openai model from `config.openai_model` — do NOT hardcode a model name.
