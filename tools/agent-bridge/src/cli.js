const path = require("path");
const {
  createTask,
  ensureBridge,
  readLogs,
  readResult,
  syncTasks,
  taskStatus,
  updateTaskResult
} = require("./bridge");

function parseArgs(argv) {
  const positional = [];
  const options = {};
  for (let index = 0; index < argv.length; index += 1) {
    const value = argv[index];
    if (value.startsWith("--")) {
      const key = value.slice(2);
      const next = argv[index + 1];
      if (!next || next.startsWith("--")) {
        options[key] = true;
      } else {
        options[key] = next;
        index += 1;
      }
    } else {
      positional.push(value);
    }
  }
  return { positional, options };
}

function listFromOption(value) {
  if (!value) return [];
  return String(value)
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

async function runCli(argv) {
  const { positional, options } = parseArgs(argv);
  const command = positional[0];
  const projectRoot = process.cwd();

  if (!command) {
    throw new Error("Usage: bridge <init|new|watch|status|result|log>");
  }

  if (command === "init") {
    const state = ensureBridge(projectRoot);
    console.log(`Initialized agent bridge in ${path.join(projectRoot, ".agent-bridge")}`);
    console.log(`Tasks tracked: ${state.tasks.length}`);
    return;
  }

  if (command === "new") {
    const title = positional.slice(1).join(" ").trim() || String(options.title || "").trim();
    const request = String(options.request || title).trim();
    if (!title) {
      throw new Error("bridge new requires a task title");
    }
    const task = createTask(projectRoot, title, request);
    console.log(task.id);
    return;
  }

  if (command === "watch") {
    const tasks = syncTasks(projectRoot);
    console.log(`Active tasks: ${tasks.length}`);
    tasks.forEach((task) => console.log(`${task.id} ${task.status} ${task.title}`));
    return;
  }

  if (command === "status") {
    const tasks = taskStatus(projectRoot);
    if (!tasks.length) {
      console.log("No agent bridge tasks.");
      return;
    }
    tasks.forEach((task) => {
      console.log(`${task.id} | ${task.status} | ${task.title}`);
    });
    return;
  }

  if (command === "result") {
    const id = positional[1] || options.id;
    if (!id) {
      throw new Error("bridge result requires a task id");
    }
    if (options.summary || options.files || options.commands || options.tests || options.blockers || options.next || options.status) {
      const task = updateTaskResult(projectRoot, id, {
        status: options.status ? String(options.status) : "reported",
        summary: options.summary ? String(options.summary) : "",
        filesChanged: listFromOption(options.files),
        commandsRun: listFromOption(options.commands),
        testsRun: listFromOption(options.tests),
        blockers: options.blockers ? String(options.blockers) : "None.",
        nextRecommendedTask: options.next ? String(options.next) : "None."
      });
      console.log(path.join(projectRoot, task.resultPath));
      return;
    }
    console.log(readResult(projectRoot, id));
    return;
  }

  if (command === "log") {
    const logs = readLogs(projectRoot);
    if (!logs.length) {
      console.log("No logs.");
      return;
    }
    logs.forEach((entry) => {
      console.log(`# ${entry.file}`);
      process.stdout.write(entry.content);
    });
    return;
  }

  throw new Error(`Unknown command: ${command}`);
}

module.exports = { runCli };
