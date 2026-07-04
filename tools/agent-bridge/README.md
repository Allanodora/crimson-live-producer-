# agent-bridge

`agent-bridge` is a project-agnostic local coordination layer for ChatGPT and Codex.

## Layout

- Reusable code lives in `tools/agent-bridge/`
- Project-local state lives in `.agent-bridge/`
- No project name is hardcoded
- All paths are resolved from the current working directory

## Commands

Run from any repo root after copying `tools/agent-bridge/` into that repo:

```bash
node tools/agent-bridge/bin/bridge.js init
node tools/agent-bridge/bin/bridge.js new "Task title" --request "Full request"
node tools/agent-bridge/bin/bridge.js watch
node tools/agent-bridge/bin/bridge.js status
node tools/agent-bridge/bin/bridge.js result <task-id>
node tools/agent-bridge/bin/bridge.js log
```

## State

Project-local state is stored in:

```text
.agent-bridge/
  inbox/
  active/
  outbox/
  logs/
  state.json
```

## Safety

- Never deletes tasks
- Never auto-commits
- Never runs destructive commands
- Logs every action
- Writes human-readable markdown reports

## Copy To Another Repo

1. Copy `tools/agent-bridge/` into the new repo.
2. Add npm scripts or shell aliases that call `node tools/agent-bridge/bin/bridge.js`.
3. Run `bridge init` from that repo root.
