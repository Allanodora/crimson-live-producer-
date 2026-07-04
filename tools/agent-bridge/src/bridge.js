const fs = require("fs");
const path = require("path");

function nowIso() {
  return new Date().toISOString();
}

function slugify(value) {
  return String(value || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48) || "task";
}

function taskId(title) {
  return `${new Date().toISOString().replace(/[-:.TZ]/g, "").slice(0, 14)}-${slugify(title)}`;
}

function bridgeRoot(projectRoot) {
  return path.join(projectRoot, ".agent-bridge");
}

function statePath(projectRoot) {
  return path.join(bridgeRoot(projectRoot), "state.json");
}

function ensureDir(dirPath) {
  fs.mkdirSync(dirPath, { recursive: true });
}

function ensureBridge(projectRoot) {
  const root = bridgeRoot(projectRoot);
  const dirs = ["inbox", "active", "outbox", "logs"];
  ensureDir(root);
  dirs.forEach((dir) => ensureDir(path.join(root, dir)));
  const file = statePath(projectRoot);
  if (!fs.existsSync(file)) {
    const initial = {
      version: 1,
      projectPath: projectRoot,
      createdAt: nowIso(),
      updatedAt: nowIso(),
      tasks: []
    };
    fs.writeFileSync(file, JSON.stringify(initial, null, 2));
  }
  const state = readState(projectRoot);
  hydrateInboxTasks(projectRoot, state);
  writeState(projectRoot, state);
  return state;
}

function readState(projectRoot) {
  return JSON.parse(fs.readFileSync(statePath(projectRoot), "utf8"));
}

function writeState(projectRoot, state) {
  state.updatedAt = nowIso();
  fs.writeFileSync(statePath(projectRoot), JSON.stringify(state, null, 2));
}

function appendLog(projectRoot, message) {
  ensureBridge(projectRoot);
  const logFile = path.join(bridgeRoot(projectRoot), "logs", `${nowIso().slice(0, 10)}.log`);
  fs.appendFileSync(logFile, `[${nowIso()}] ${message}\n`);
}

function hydrateInboxTasks(projectRoot, state) {
  const inboxDir = path.join(bridgeRoot(projectRoot), "inbox");
  const known = new Set(state.tasks.map((task) => task.id));
  const files = fs.existsSync(inboxDir) ? fs.readdirSync(inboxDir).filter((file) => file.endsWith(".md")) : [];
  for (const file of files) {
    const id = file.replace(/\.md$/, "");
    if (known.has(id)) continue;
    const content = fs.readFileSync(path.join(inboxDir, file), "utf8");
    const titleMatch = content.match(/- Title: (.+)/);
    const createdMatch = content.match(/- Created: (.+)/);
    const requestIndex = content.indexOf("## Request\n");
    state.tasks.push({
      id,
      title: titleMatch ? titleMatch[1].trim() : id,
      request: requestIndex >= 0 ? content.slice(requestIndex + "## Request\n".length).trim() : "",
      status: "new",
      createdAt: createdMatch ? createdMatch[1].trim() : nowIso(),
      updatedAt: nowIso(),
      projectPath: projectRoot,
      inboxPath: path.join(".agent-bridge", "inbox", file),
      activePath: path.join(".agent-bridge", "active", file),
      resultPath: path.join(".agent-bridge", "outbox", file),
      filesChanged: [],
      commandsRun: [],
      testsRun: [],
      summary: "",
      blockers: "",
      nextRecommendedTask: ""
    });
  }
}

function taskTemplate(task) {
  return [
    `# Task ${task.id}`,
    "",
    `- Title: ${task.title}`,
    `- Status: ${task.status}`,
    `- Created: ${task.createdAt}`,
    `- Project: ${task.projectPath}`,
    "",
    "## Request",
    task.request,
    ""
  ].join("\n");
}

function resultTemplate(task) {
  const lines = [];
  const block = (items) => (items && items.length ? items.map((item) => `- ${item}`).join("\n") : "- None");
  lines.push(`# Result ${task.id}`);
  lines.push("");
  lines.push(`- task id: ${task.id}`);
  lines.push(`- project path: ${task.projectPath}`);
  lines.push(`- title: ${task.title}`);
  lines.push(`- status: ${task.status}`);
  lines.push(`- created: ${task.createdAt}`);
  lines.push(`- updated: ${task.updatedAt}`);
  lines.push("");
  lines.push("## Summary");
  lines.push(task.summary || "Pending summary.");
  lines.push("");
  lines.push("## Files Changed");
  lines.push(block(task.filesChanged));
  lines.push("");
  lines.push("## Commands Run");
  lines.push(block(task.commandsRun));
  lines.push("");
  lines.push("## Tests Run");
  lines.push(block(task.testsRun));
  lines.push("");
  lines.push("## Blockers");
  lines.push(task.blockers || "None.");
  lines.push("");
  lines.push("## Next Recommended Task");
  lines.push(task.nextRecommendedTask || "None.");
  lines.push("");
  return lines.join("\n");
}

function createTask(projectRoot, title, request) {
  const state = ensureBridge(projectRoot);
  const id = taskId(title);
  const task = {
    id,
    title,
    request,
    status: "new",
    createdAt: nowIso(),
    updatedAt: nowIso(),
    projectPath: projectRoot,
    inboxPath: path.join(".agent-bridge", "inbox", `${id}.md`),
    activePath: path.join(".agent-bridge", "active", `${id}.md`),
    resultPath: path.join(".agent-bridge", "outbox", `${id}.md`),
    filesChanged: [],
    commandsRun: [],
    testsRun: [],
    summary: "",
    blockers: "",
    nextRecommendedTask: ""
  };
  fs.writeFileSync(path.join(projectRoot, task.inboxPath), taskTemplate(task));
  state.tasks.push(task);
  writeState(projectRoot, state);
  appendLog(projectRoot, `task created ${id}: ${title}`);
  return task;
}

function syncTasks(projectRoot) {
  const state = ensureBridge(projectRoot);
  for (const task of state.tasks) {
    const activeFile = path.join(projectRoot, task.activePath);
    if (!fs.existsSync(activeFile)) {
      fs.writeFileSync(activeFile, taskTemplate({ ...task, status: "active" }));
      task.status = "active";
      task.updatedAt = nowIso();
      appendLog(projectRoot, `task activated ${task.id}`);
    }
  }
  writeState(projectRoot, state);
  return state.tasks;
}

function taskStatus(projectRoot) {
  const state = ensureBridge(projectRoot);
  return state.tasks;
}

function updateTaskResult(projectRoot, id, patch) {
  const state = ensureBridge(projectRoot);
  const task = state.tasks.find((item) => item.id === id);
  if (!task) {
    throw new Error(`Unknown task id: ${id}`);
  }
  Object.assign(task, patch, { status: patch.status || "reported", updatedAt: nowIso() });
  const output = resultTemplate(task);
  fs.writeFileSync(path.join(projectRoot, task.resultPath), output);
  writeState(projectRoot, state);
  appendLog(projectRoot, `result updated ${task.id}`);
  return task;
}

function readResult(projectRoot, id) {
  const state = ensureBridge(projectRoot);
  const task = state.tasks.find((item) => item.id === id);
  if (!task) {
    throw new Error(`Unknown task id: ${id}`);
  }
  const file = path.join(projectRoot, task.resultPath);
  return fs.existsSync(file) ? fs.readFileSync(file, "utf8") : "";
}

function readLogs(projectRoot) {
  ensureBridge(projectRoot);
  const dir = path.join(bridgeRoot(projectRoot), "logs");
  const files = fs.readdirSync(dir).sort();
  return files.map((file) => ({
    file,
    content: fs.readFileSync(path.join(dir, file), "utf8")
  }));
}

module.exports = {
  appendLog,
  bridgeRoot,
  createTask,
  ensureBridge,
  readLogs,
  readResult,
  syncTasks,
  taskStatus,
  updateTaskResult
};
