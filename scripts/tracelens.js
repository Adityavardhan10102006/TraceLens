#!/usr/bin/env node
"use strict";

/**
 * TraceLens Native Operational CLI (Docker-Free Runtime).
 *
 * Subcommands:
 *   dev      Start API, Next.js dev server, and background worker
 *   start    Start API, Next.js production server, and background worker
 *   stop     Stop tracked TraceLens processes cleanly
 *   status   Report tracked PIDs and live service health probes
 *   doctor   Verify Node, Python, PostgreSQL, ClickHouse, Redis, OTel, and AI readiness
 *   migrate  Run Alembic PostgreSQL migrations and/or ClickHouse schema init
 *   worker   Run the background alert evaluation worker
 *   backup   Create SHA-256 verified PostgreSQL & ClickHouse backups
 *   restore  Restore PostgreSQL or ClickHouse from backup (--confirm-restore required)
 */

const crypto = require("crypto");
const fs = require("fs");
const http = require("http");
const https = require("https");
const net = require("net");
const path = require("path");
const { spawn, spawnSync } = require("child_process");
const zlib = require("zlib");

const { loadEnv, redactSecrets, resolveRuntimeConfig, validateConfig } = require("./env");
const {
  cleanupStaleInfraPids,
  detectInfrastructure,
  printInfraInstallGuidance,
  runSetup,
  startLocalInfra,
  stopLocalInfra,
} = require("./infra");

const ROOT_DIR = path.resolve(__dirname, "..");
const BACKEND_DIR = path.join(ROOT_DIR, "backend");
const RUNTIME_DIR = path.join(ROOT_DIR, ".tracelens");
const PIDS_FILE = path.join(RUNTIME_DIR, "pids.json");

function isWin() {
  return process.platform === "win32";
}

function resolvePnpmCommand(args) {
  if (isWin()) {
    return { cmd: "cmd.exe", args: ["/c", "pnpm", ...args] };
  }
  return { cmd: "pnpm", args };
}

function runSync(cmd, args, opts = {}) {
  return spawnSync(cmd, args, {
    cwd: opts.cwd || ROOT_DIR,
    env: opts.env || process.env,
    encoding: "utf8",
    shell: false,
    stdio: opts.stdio || ["ignore", "pipe", "pipe"],
  });
}

function checkPortFree(port, host = "127.0.0.1") {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once("error", () => resolve(false));
    srv.once("listening", () => {
      srv.close(() => resolve(true));
    });
    srv.listen(port, host);
  });
}

function probeTcp(host, port, timeoutMs = 1500) {
  return new Promise((resolve) => {
    const start = Date.now();
    const sock = new net.Socket();
    sock.setTimeout(timeoutMs);
    sock.once("connect", () => {
      const ms = Date.now() - start;
      sock.destroy();
      resolve({ ok: true, latencyMs: ms, message: "Connected" });
    });
    sock.once("timeout", () => {
      sock.destroy();
      resolve({ ok: false, latencyMs: null, message: "Timeout" });
    });
    sock.once("error", (err) => {
      resolve({ ok: false, latencyMs: null, message: err.code || err.message });
    });
    sock.connect(port, host);
  });
}

function probeHttp(urlStr, timeoutMs = 2000, headers = {}) {
  return new Promise((resolve) => {
    const start = Date.now();
    let parsed;
    try {
      parsed = new URL(urlStr);
    } catch {
      resolve({ ok: false, statusCode: null, body: "", latencyMs: null, message: "Invalid URL" });
      return;
    }
    const client = parsed.protocol === "https:" ? https : http;
    const req = client.get(
      {
        hostname: parsed.hostname,
        port: parsed.port || (parsed.protocol === "https:" ? 443 : 80),
        path: `${parsed.pathname}${parsed.search}`,
        headers,
        timeout: timeoutMs,
      },
      (res) => {
        const chunks = [];
        res.on("data", (c) => chunks.push(c));
        res.on("end", () => {
          const ms = Date.now() - start;
          const body = Buffer.concat(chunks).toString("utf8");
          resolve({
            ok: res.statusCode >= 200 && res.statusCode < 400,
            statusCode: res.statusCode,
            body,
            latencyMs: ms,
            message: `HTTP ${res.statusCode}`,
          });
        });
      }
    );
    req.on("timeout", () => {
      req.destroy();
      resolve({ ok: false, statusCode: null, body: "", latencyMs: null, message: "Timeout" });
    });
    req.on("error", (err) => {
      resolve({
        ok: false,
        statusCode: null,
        body: "",
        latencyMs: null,
        message: err.code || err.message,
      });
    });
  });
}

function probeRedisPing(host, port, timeoutMs = 1500) {
  return new Promise((resolve) => {
    const start = Date.now();
    const sock = new net.Socket();
    sock.setTimeout(timeoutMs);
    let data = "";
    sock.once("connect", () => {
      sock.write("*1\r\n$4\r\nPING\r\n");
    });
    sock.on("data", (chunk) => {
      data += chunk.toString("utf8");
      if (data.includes("\r\n")) {
        const ms = Date.now() - start;
        sock.destroy();
        if (data.startsWith("+PONG")) {
          resolve({ ok: true, latencyMs: ms, message: "PONG" });
        } else {
          resolve({ ok: false, latencyMs: ms, message: data.trim() });
        }
      }
    });
    sock.once("timeout", () => {
      sock.destroy();
      resolve({ ok: false, latencyMs: null, message: "Timeout" });
    });
    sock.once("error", (err) => {
      resolve({ ok: false, latencyMs: null, message: err.code || err.message });
    });
    sock.connect(port, host);
  });
}

function ensureRuntimeDir() {
  fs.mkdirSync(RUNTIME_DIR, { recursive: true });
}

function savePids(records) {
  ensureRuntimeDir();
  fs.writeFileSync(PIDS_FILE, JSON.stringify({ updatedAt: new Date().toISOString(), processes: records }, null, 2));
}

function readPids() {
  if (!fs.existsSync(PIDS_FILE)) return [];
  try {
    const parsed = JSON.parse(fs.readFileSync(PIDS_FILE, "utf8"));
    return Array.isArray(parsed.processes) ? parsed.processes : [];
  } catch {
    return [];
  }
}

function isPidAlive(pid) {
  if (!pid || typeof pid !== "number") return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function killPidTree(pid) {
  if (!pid || !isPidAlive(pid)) return false;
  if (isWin()) {
    const res = runSync("taskkill", ["/PID", String(pid), "/T", "/F"]);
    return res.status === 0;
  }
  try {
    process.kill(pid, "SIGTERM");
    return true;
  } catch {
    return false;
  }
}

function prefixStream(stream, label, env, outStream) {
  let buf = "";
  stream.on("data", (chunk) => {
    buf += chunk.toString("utf8");
    const lines = buf.split(/\r?\n/);
    buf = lines.pop() || "";
    for (const line of lines) {
      outStream.write(`[${label}] ${redactSecrets(line, env)}\n`);
    }
  });
  stream.on("end", () => {
    if (buf.length > 0) {
      outStream.write(`[${label}] ${redactSecrets(buf, env)}\n`);
    }
  });
}

async function cmdStartOrDev({ mode }) {
  const { env } = loadEnv(ROOT_DIR);
  if (mode === "start" && !env.TRACELENS_ENV) {
    env.TRACELENS_ENV = "production";
  }
  const config = resolveRuntimeConfig(env);
  const validation = validateConfig(config, env, { requireProduction: mode === "start" });

  for (const w of validation.warnings) {
    console.warn(`[WARN] ${w}`);
  }
  if (!validation.valid) {
    for (const e of validation.errors) {
      console.error(`[ERROR] ${e}`);
    }
    process.exit(1);
  }

  const apiFree = await checkPortFree(config.apiPort);
  if (!apiFree) {
    console.error(`[ERROR] API port ${config.apiPort} is already in use. Run 'pnpm tracelens stop' or change TRACELENS_API_PORT.`);
    process.exit(1);
  }
  const webFree = await checkPortFree(config.webPort);
  if (!webFree) {
    console.error(`[ERROR] Web port ${config.webPort} is already in use. Run 'pnpm tracelens stop' or change PORT.`);
    process.exit(1);
  }

  const apiArgs = [
    "-m",
    "uvicorn",
    "app.main:app",
    "--host",
    config.apiHost,
    "--port",
    String(config.apiPort),
  ];
  if (mode === "dev") apiArgs.push("--reload");

  const webCmd = resolvePnpmCommand(
    mode === "dev"
      ? ["--filter", "tracelens-web", "dev", "--port", String(config.webPort)]
      : ["--filter", "tracelens-web", "start", "-p", String(config.webPort)]
  );

  const specs = [
    { name: "API", cmd: "python", args: apiArgs, cwd: BACKEND_DIR },
    { name: "WEB", cmd: webCmd.cmd, args: webCmd.args, cwd: ROOT_DIR },
    { name: "WORKER", cmd: "python", args: ["-m", "app.workers.main"], cwd: BACKEND_DIR },
  ];

  const children = [];
  const pidRecords = [];
  let shuttingDown = false;

  const shutdown = (exitCode = 0) => {
    if (shuttingDown) return;
    shuttingDown = true;
    console.log("\n[TRACELENS] Shutting down native processes...");
    for (const { child } of children) {
      if (child.pid) killPidTree(child.pid);
    }
    if (fs.existsSync(PIDS_FILE)) {
      fs.unlinkSync(PIDS_FILE);
    }
    process.exit(exitCode);
  };

  process.on("SIGINT", () => shutdown(0));
  process.on("SIGTERM", () => shutdown(0));

  for (const spec of specs) {
    const child = spawn(spec.cmd, spec.args, {
      cwd: spec.cwd,
      env,
      shell: false,
      stdio: ["ignore", "pipe", "pipe"],
    });
    children.push({ name: spec.name, child });
    pidRecords.push({ name: spec.name, pid: child.pid, startedAt: new Date().toISOString() });
    prefixStream(child.stdout, spec.name, env, process.stdout);
    prefixStream(child.stderr, spec.name, env, process.stderr);

    child.on("exit", (code) => {
      if (!shuttingDown) {
        console.error(`[${spec.name}] exited unexpectedly with code ${code}`);
        shutdown(code || 1);
      }
    });
  }

  savePids(pidRecords);
  console.log(
    `[TRACELENS] Launched API (:${config.apiPort}), WEB (:${config.webPort}), and WORKER in ${mode} mode.`
  );
}

async function cmdStop() {
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const records = readPids();
  let stoppedAny = false;

  for (const rec of records) {
    if (isPidAlive(rec.pid)) {
      const ok = killPidTree(rec.pid);
      console.log(`${ok ? "✓" : "!"} ${rec.name} (PID ${rec.pid}) ${ok ? "stopped" : "could not be stopped"}`);
      stoppedAny = true;
    } else {
      console.log(`- ${rec.name} (PID ${rec.pid}) already exited.`);
    }
  }

  if (fs.existsSync(PIDS_FILE)) {
    fs.unlinkSync(PIDS_FILE);
  }

  if (!stoppedAny) {
    console.log(`No tracked PIDs active. Checked ports API :${config.apiPort} and WEB :${config.webPort}.`);
  }
}

async function cmdStatus() {
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const pids = readPids();

  console.log("TraceLens Native Process & Service Status");
  console.log("=".repeat(64));
  if (pids.length === 0) {
    console.log("Tracked Processes: None (.tracelens/pids.json not present)");
  } else {
    for (const p of pids) {
      const alive = isPidAlive(p.pid);
      console.log(`Process ${p.name.padEnd(8)} PID=${String(p.pid).padEnd(8)} ${alive ? "RUNNING" : "STOPPED"}`);
    }
  }

  console.log("\nLive Connectivity Probes:");
  const [apiHealth, apiReady, webRes, pgRes, chRes, redisRes, otelRes] = await Promise.all([
    probeHttp(`${config.apiLocalUrl}/healthz`),
    probeHttp(`${config.apiLocalUrl}/readyz`),
    probeHttp(`${config.webLocalUrl}/`),
    probeTcp(config.postgres.host, config.postgres.port),
    probeHttp(`${config.clickhouse.httpUrl}/ping`),
    probeRedisPing(config.redis.host, config.redis.port),
    probeTcp(config.otel.host, config.otel.port),
  ]);

  const rows = [
    ["FastAPI (/healthz)", apiHealth],
    ["FastAPI (/readyz)", apiReady],
    ["Next.js Web (/)", webRes],
    [`PostgreSQL (${config.postgres.host}:${config.postgres.port})`, pgRes],
    [`ClickHouse (${config.clickhouse.host}:${config.clickhouse.port})`, chRes],
    [`Redis (${config.redis.host}:${config.redis.port})`, redisRes],
    [`OTel Collector (${config.otel.host}:${config.otel.port})`, otelRes],
  ];

  for (const [label, res] of rows) {
    const state = res.ok ? "ONLINE" : "OFFLINE";
    const lat = res.latencyMs !== null ? `${res.latencyMs}ms` : "-";
    console.log(`- ${label.padEnd(38)} ${state.padEnd(9)} ${lat.padEnd(8)} (${res.message})`);
  }
}

async function runDoctorChecks(rootDir = ROOT_DIR) {
  const { env, envFilePresent } = loadEnv(rootDir);
  const config = resolveRuntimeConfig(env);
  const infra = detectInfrastructure(config);
  const checks = [];

  const record = (name, status, detail) => {
    checks.push({ name, status, detail });
  };

  // 1. Node.js & pnpm
  const nodeMajor = Number(process.versions.node.split(".")[0]);
  record(
    "Node.js Runtime",
    nodeMajor >= 20 ? "PASS" : "FAIL",
    `v${process.versions.node} (required >=20)`
  );
  const pnpmCmd = resolvePnpmCommand(["--version"]);
  const pnpmRes = runSync(pnpmCmd.cmd, pnpmCmd.args, { cwd: rootDir });
  record(
    "pnpm Package Manager",
    pnpmRes.status === 0 ? "PASS" : "FAIL",
    pnpmRes.status === 0 ? `v${pnpmRes.stdout.trim()}` : "pnpm not found in PATH"
  );

  // 2. Python & backend dependencies
  const pyCheck = runSync(
    "python",
    ["-c", "import sys, fastapi, sqlalchemy, alembic, httpx; print(sys.version.split()[0])"],
    { cwd: BACKEND_DIR, env }
  );
  record(
    "Python & Backend Packages",
    pyCheck.status === 0 ? "PASS" : "FAIL",
    pyCheck.status === 0
      ? `Python ${pyCheck.stdout.trim()} (fastapi, sqlalchemy, alembic, httpx)`
      : (pyCheck.stderr || "Python or required packages missing").split(/\r?\n/)[0]
  );

  // 3. Environment & validation
  const validation = validateConfig(config, env, { requireProduction: config.isProduction });
  if (!envFilePresent && config.isProduction) {
    record("Environment Config (.env)", "FAIL", ".env file missing in production mode");
  } else if (!validation.valid) {
    record("Environment Config (.env)", "FAIL", validation.errors.join("; "));
  } else if (validation.warnings.length > 0) {
    record("Environment Config (.env)", "WARNING", validation.warnings.join("; "));
  } else {
    record(
      "Environment Config (.env)",
      envFilePresent ? "PASS" : "NOT CONFIGURED",
      envFilePresent
        ? `Loaded .env (env=${config.envName})`
        : "Using environment defaults (.env not present)"
    );
  }

  // 4. Writable directories
  try {
    ensureRuntimeDir();
    fs.accessSync(RUNTIME_DIR, fs.constants.W_OK);
    record("Runtime Directory (.tracelens)", "PASS", RUNTIME_DIR);
  } catch (err) {
    record("Runtime Directory (.tracelens)", "FAIL", err.message);
  }

  // 5. Port availability
  const apiFree = await checkPortFree(config.apiPort);
  const webFree = await checkPortFree(config.webPort);
  record(
    `API Port (${config.apiPort})`,
    apiFree ? "PASS" : "FAIL",
    apiFree ? "Available" : "Port already occupied"
  );
  record(
    `Web Port (${config.webPort})`,
    webFree ? "PASS" : "FAIL",
    webFree ? "Available" : "Port already occupied"
  );

  // 6. PostgreSQL connectivity & Alembic migration state
  const pgProbe = runSync(
    "python",
    [
      "-c",
      [
        "import asyncio, os, asyncpg",
        "async def main():",
        "  url = os.environ['DATABASE_URL'].replace('postgresql+asyncpg://', 'postgresql://')",
        "  conn = await asyncpg.connect(url, timeout=3)",
        "  ver = await conn.fetchval('SELECT version()')",
        "  await conn.close()",
        "  print(ver.split(',')[0])",
        "asyncio.run(main())",
      ].join("\n"),
    ],
    { cwd: BACKEND_DIR, env: { ...env, DATABASE_URL: config.databaseUrl } }
  );
  if (pgProbe.status === 0) {
    record("PostgreSQL Connectivity", "PASS", pgProbe.stdout.trim());
    const mig = runSync("python", ["-m", "alembic", "current"], {
      cwd: BACKEND_DIR,
      env: { ...env, DATABASE_URL: config.databaseUrl },
    });
    record(
      "PostgreSQL Alembic State",
      mig.status === 0 ? "PASS" : "FAIL",
      mig.status === 0 ? (mig.stdout.trim() || "No revision applied yet") : mig.stderr.trim()
    );
  } else {
    const pgMissing = !infra.postgres.external && !infra.postgres.executable;
    record(
      "PostgreSQL Connectivity",
      pgMissing ? "BLOCKED" : "FAIL",
      pgMissing
        ? infra.postgres.installHint
        : (pgProbe.stderr || "PostgreSQL unreachable").split(/\r?\n/).slice(-2)[0]
    );
    record(
      "PostgreSQL Alembic State",
      pgMissing ? "BLOCKED" : "FAIL",
      "Skipped because PostgreSQL is unreachable"
    );
  }

  // 7. ClickHouse connectivity & schema
  const chAuth = config.clickhouse.password
    ? `${config.clickhouse.user}:${config.clickhouse.password}`
    : config.clickhouse.user;
  const chHeaders = {
    Authorization: `Basic ${Buffer.from(chAuth).toString("base64")}`,
  };
  const chVer = await probeHttp(
    `${config.clickhouse.httpUrl}/?query=SELECT%20version()`,
    2000,
    chHeaders
  );
  if (chVer.ok) {
    record("ClickHouse Connectivity", "PASS", `v${chVer.body.trim()}`);
    const chTbl = await probeHttp(
      `${config.clickhouse.httpUrl}/?query=${encodeURIComponent(
        `SELECT count() FROM system.tables WHERE database='${config.clickhouse.db}' AND name IN ('telemetry_logs','telemetry_spans','telemetry_metrics')`
      )}`,
      2000,
      chHeaders
    );
    const count = Number(chTbl.body.trim() || 0);
    record(
      "ClickHouse Telemetry Schema",
      chTbl.ok && count === 3 ? "PASS" : "FAIL",
      chTbl.ok ? `${count}/3 telemetry tables present in '${config.clickhouse.db}'` : chTbl.message
    );
  } else {
    const chMissing = !infra.clickhouse.external && !infra.clickhouse.executable;
    record(
      "ClickHouse Connectivity",
      chMissing ? "BLOCKED" : "FAIL",
      chMissing ? infra.clickhouse.installHint : chVer.message
    );
    record(
      "ClickHouse Telemetry Schema",
      chMissing ? "BLOCKED" : "FAIL",
      "Skipped because ClickHouse is unreachable"
    );
  }

  // 8. Redis connectivity
  const redisRes = await probeRedisPing(config.redis.host, config.redis.port);
  const redisMissing = !redisRes.ok && !infra.redis.external && !infra.redis.executable;
  record(
    "Redis Connectivity",
    redisRes.ok ? "PASS" : redisMissing ? "BLOCKED" : "FAIL",
    redisRes.ok
      ? `PONG (${redisRes.latencyMs}ms)`
      : redisMissing
      ? infra.redis.installHint
      : redisRes.message
  );

  // 9. OTel Collector
  const otelRes = await probeTcp(config.otel.host, config.otel.port);
  record(
    "OpenTelemetry Collector",
    otelRes.ok ? "PASS" : "NOT CONFIGURED",
    otelRes.ok ? `Listening on ${config.otel.host}:${config.otel.port}` : `${config.otel.endpoint} unreachable`
  );

  // 10. AI Provider configuration
  if (!config.ai.enabled) {
    record("AI Investigation Provider", "NOT CONFIGURED", "Disabled (TRACELENS_AI_ENABLED=false)");
  } else if (config.ai.provider !== "mock" && !config.ai.hasApiKey) {
    record(
      "AI Investigation Provider",
      "FAIL",
      `Enabled for '${config.ai.provider}' but TRACELENS_AI_API_KEY is missing`
    );
  } else {
    record(
      "AI Investigation Provider",
      "PASS",
      `Enabled (${config.ai.provider} / ${config.ai.model})`
    );
  }

  return checks;
}

async function cmdDoctor(args = []) {
  const checks = await runDoctorChecks(ROOT_DIR);
  const summary = {
    pass: checks.filter((c) => c.status === "PASS").length,
    fail: checks.filter((c) => c.status === "FAIL").length,
    warning: checks.filter((c) => c.status === "WARNING").length,
    notConfigured: checks.filter((c) => c.status === "NOT CONFIGURED").length,
    blocked: checks.filter((c) => c.status === "BLOCKED").length,
  };
  const hasBlocking = summary.fail > 0 || summary.blocked > 0;

  if (args.includes("--json")) {
    console.log(JSON.stringify({ summary, checks }, null, 2));
    process.exit(hasBlocking ? 1 : 0);
  }

  console.log("TraceLens Native Environment Doctor");
  console.log("=".repeat(76));
  for (const c of checks) {
    console.log(`[${c.status.padEnd(14)}] ${c.name.padEnd(30)} ${c.detail}`);
  }
  console.log("-".repeat(76));
  console.log(
    `Summary: ${summary.pass} PASS, ${summary.fail} FAIL, ${summary.warning} WARNING, ${summary.notConfigured} NOT CONFIGURED, ${summary.blocked} BLOCKED`
  );
  process.exit(hasBlocking ? 1 : 0);
}

async function cmdMigrate(args) {
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const sub = args[0] || "upgrade";
  const childEnv = { ...env, DATABASE_URL: config.databaseUrl };

  if (sub === "clickhouse") {
    const res = runSync(
      "python",
      ["-c", "import asyncio; from app.core.clickhouse import telemetry_client; asyncio.run(telemetry_client.init_schema())"],
      { cwd: BACKEND_DIR, env: childEnv, stdio: "inherit" }
    );
    process.exit(res.status || 0);
  }

  let alembicArgs = ["-m", "alembic", "upgrade", "head"];
  if (sub === "status" || sub === "current") {
    alembicArgs = ["-m", "alembic", "current"];
  } else if (sub === "heads") {
    alembicArgs = ["-m", "alembic", "heads"];
  } else if (sub !== "upgrade") {
    console.error(`Unknown migrate target '${sub}'. Expected: upgrade, status, heads, clickhouse.`);
    process.exit(1);
  }

  const res = runSync("python", alembicArgs, {
    cwd: BACKEND_DIR,
    env: childEnv,
    stdio: "inherit",
  });
  process.exit(res.status || 0);
}

function cmdWorker() {
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const child = spawn("python", ["-m", "app.workers.main"], {
    cwd: BACKEND_DIR,
    env: { ...env, DATABASE_URL: config.databaseUrl },
    shell: false,
    stdio: "inherit",
  });
  const forward = () => {
    if (child.pid) killPidTree(child.pid);
  };
  process.on("SIGINT", forward);
  process.on("SIGTERM", forward);
  child.on("exit", (code) => process.exit(code || 0));
}

function sha256File(filePath) {
  const hash = crypto.createHash("sha256");
  hash.update(fs.readFileSync(filePath));
  return hash.digest("hex");
}

async function cmdBackup(args) {
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const baseDir = path.resolve(ROOT_DIR, args[0] || "backups");
  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
  const pgDir = path.join(baseDir, "postgres");
  const chDir = path.join(baseDir, "clickhouse", stamp);

  fs.mkdirSync(pgDir, { recursive: true });
  const dumpFile = path.join(pgDir, `tracelens_pg_${config.postgres.db}_${stamp}.dump`);
  const pgRes = runSync(
    "pg_dump",
    [
      `--host=${config.postgres.host}`,
      `--port=${config.postgres.port}`,
      `--username=${config.postgres.user}`,
      `--dbname=${config.postgres.db}`,
      "--format=custom",
      "--no-owner",
      "--no-privileges",
      `--file=${dumpFile}`,
    ],
    { env: { ...env, PGPASSWORD: config.postgres.password }, stdio: "inherit" }
  );
  if (pgRes.status !== 0) {
    console.error("[ERROR] PostgreSQL pg_dump failed (ensure pg_dump is installed and PostgreSQL is running).");
    process.exit(pgRes.status || 1);
  }
  const pgSha = sha256File(dumpFile);
  fs.writeFileSync(`${dumpFile}.sha256`, `${pgSha}  ${path.basename(dumpFile)}\n`);
  console.log(`✓ PostgreSQL backup saved: ${dumpFile}`);

  // ClickHouse backup over HTTP
  fs.mkdirSync(chDir, { recursive: true });
  const chAuth = config.clickhouse.password
    ? `${config.clickhouse.user}:${config.clickhouse.password}`
    : config.clickhouse.user;
  const headers = { Authorization: `Basic ${Buffer.from(chAuth).toString("base64")}` };
  const manifestLines = [];
  for (const table of ["telemetry_logs", "telemetry_spans", "telemetry_metrics"]) {
    const ddlRes = await probeHttp(
      `${config.clickhouse.httpUrl}/?query=${encodeURIComponent(`SHOW CREATE TABLE ${config.clickhouse.db}.${table}`)}`,
      5000,
      headers
    );
    if (!ddlRes.ok) {
      console.error(`[ERROR] ClickHouse backup failed for ${table}: ${ddlRes.message}`);
      process.exit(1);
    }
    const ddlFile = path.join(chDir, `${table}.sql`);
    fs.writeFileSync(ddlFile, ddlRes.body);
    manifestLines.push(`${sha256File(ddlFile)}  ${table}.sql`);

    const dataRes = await probeHttp(
      `${config.clickhouse.httpUrl}/?query=${encodeURIComponent(`SELECT * FROM ${config.clickhouse.db}.${table} FORMAT JSONEachRow`)}`,
      15000,
      headers
    );
    const gzFile = path.join(chDir, `${table}.jsonl.gz`);
    fs.writeFileSync(gzFile, zlib.gzipSync(Buffer.from(dataRes.body, "utf8")));
    manifestLines.push(`${sha256File(gzFile)}  ${table}.jsonl.gz`);
  }
  fs.writeFileSync(path.join(chDir, "MANIFEST.sha256"), manifestLines.join("\n") + "\n");
  console.log(`✓ ClickHouse backup saved: ${chDir}`);
}

function cmdRestore(args) {
  if (!args.includes("--confirm-restore")) {
    console.error("ERROR: Restore aborted. Pass --confirm-restore to explicitly authorize database overwrite.");
    process.exit(1);
  }
  const dumpIdx = args.indexOf("--postgres");
  const dbIdx = args.indexOf("--target-db");
  if (dumpIdx === -1 || !args[dumpIdx + 1] || dbIdx === -1 || !args[dbIdx + 1]) {
    console.error("Usage: pnpm tracelens restore --postgres <dump_file> --target-db <db> --confirm-restore");
    process.exit(1);
  }
  const dumpFile = path.resolve(args[dumpIdx + 1]);
  const targetDb = args[dbIdx + 1];
  const shaFile = `${dumpFile}.sha256`;
  if (fs.existsSync(shaFile)) {
    const expected = fs.readFileSync(shaFile, "utf8").trim().split(/\s+/)[0];
    const actual = sha256File(dumpFile);
    if (expected !== actual) {
      console.error(`ERROR: SHA-256 mismatch for ${dumpFile}`);
      process.exit(1);
    }
  }
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const res = runSync(
    "pg_restore",
    [
      `--host=${config.postgres.host}`,
      `--port=${config.postgres.port}`,
      `--username=${config.postgres.user}`,
      `--dbname=${targetDb}`,
      "--clean",
      "--if-exists",
      "--no-owner",
      "--no-privileges",
      dumpFile,
    ],
    { env: { ...env, PGPASSWORD: config.postgres.password }, stdio: "inherit" }
  );
  process.exit(res.status || 0);
}

function cmdSetup() {
  const res = runSetup(ROOT_DIR);
  console.log("TraceLens Native Setup");
  console.log("=".repeat(64));
  console.log(
    res.createdEnv
      ? `✓ Created .env from .env.example at ${res.envPath}`
      : `✓ Using existing .env at ${res.envPath}`
  );
  console.log("✓ Runtime directories (.tracelens, backups) ready.");
  printInfraInstallGuidance(resolveRuntimeConfig(loadEnv(ROOT_DIR).env), res.infra, false);
  console.log("\nNext steps:");
  console.log("  1. Review .env and set database/ClickHouse/Redis URLs if external.");
  console.log("  2. Run: pnpm tracelens doctor");
  console.log("  3. Run: pnpm tracelens migrate upgrade && pnpm tracelens migrate clickhouse");
  console.log("  4. Run: pnpm tracelens dev");
}

async function cmdInfra(args) {
  const sub = args[0] || "status";
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const infra = detectInfrastructure(config);

  if (sub === "install") {
    printInfraInstallGuidance(config, infra, args.includes("--apply"));
    return;
  }
  if (sub === "start") {
    const ok = await startLocalInfra({ probeTcp, probeHttp, probeRedisPing });
    process.exit(ok ? 0 : 1);
  }
  if (sub === "stop") {
    stopLocalInfra();
    return;
  }
  if (sub === "restart") {
    stopLocalInfra();
    const ok = await startLocalInfra({ probeTcp, probeHttp, probeRedisPing });
    process.exit(ok ? 0 : 1);
  }
  if (sub === "status") {
    const active = cleanupStaleInfraPids();
    console.log("TraceLens Native Infrastructure Status");
    console.log("=".repeat(72));
    const [pgRes, chRes, redRes, otRes] = await Promise.all([
      probeTcp(config.postgres.host, config.postgres.port),
      probeHttp(`${config.clickhouse.httpUrl}/ping`),
      probeRedisPing(config.redis.host, config.redis.port),
      probeTcp(config.otel.host, config.otel.port),
    ]);
    const probes = { postgres: pgRes, clickhouse: chRes, redis: redRes, otel: otRes };
    for (const [key, item] of Object.entries(infra)) {
      const p = probes[key];
      const conn = p.ok ? `ONLINE (${p.latencyMs}ms)` : `OFFLINE (${p.message})`;
      const mode = item.external ? "external" : item.executable ? "local-bin" : "not-installed";
      console.log(`- ${item.name.padEnd(25)} ${conn.padEnd(24)} [${mode}]`);
    }
    if (active.length > 0) {
      console.log("\nManaged local PIDs:", active.map((a) => `${a.name}:${a.pid}`).join(", "));
    }
    return;
  }

  console.error(`Unknown infra subcommand '${sub}'. Expected: install, start, stop, status.`);
  process.exit(1);
}

function printHelp() {
  console.log(`TraceLens Native CLI

Usage: pnpm tracelens <command> [options]

Commands:
  setup     Initialize .env, runtime directories, and inspect native dependencies
  infra     Manage native infrastructure (install|start|stop|restart|status)
  dev       Start FastAPI (--reload), Next.js dev server, and background worker
  start     Start FastAPI, Next.js production server, and background worker
  restart   Stop tracked processes and restart in dev or start mode
  stop      Stop tracked native processes cleanly
  status    Show tracked process PIDs and live dependency health probes
  doctor    Verify runtime & backing services (--json for machine-readable output)
  migrate   Run Alembic migrations (upgrade|status|heads|clickhouse)
  worker    Run the background alert evaluation worker
  backup    Create SHA-256 verified PostgreSQL and ClickHouse backups
  restore   Restore PostgreSQL from backup (--postgres <file> --target-db <db> --confirm-restore)`);
}

async function main() {
  const [, , cmd, ...args] = process.argv;
  switch (cmd) {
    case "setup":
      cmdSetup();
      break;
    case "infra":
      await cmdInfra(args);
      break;
    case "dev":
      await cmdStartOrDev({ mode: "dev" });
      break;
    case "start":
      await cmdStartOrDev({ mode: "start" });
      break;
    case "stop":
      await cmdStop();
      break;
    case "restart":
      await cmdStop();
      await cmdStartOrDev({ mode: args[0] === "start" ? "start" : "dev" });
      break;
    case "status":
      await cmdStatus();
      break;
    case "doctor":
      await cmdDoctor(args);
      break;
    case "migrate":
      await cmdMigrate(args);
      break;
    case "worker":
      cmdWorker();
      break;
    case "backup":
      await cmdBackup(args);
      break;
    case "restore":
      cmdRestore(args);
      break;
    default:
      printHelp();
      process.exit(cmd && cmd !== "--help" && cmd !== "-h" ? 1 : 0);
  }
}

if (require.main === module) {
  main().catch((err) => {
    console.error("[TRACELENS ERROR]", err.message);
    process.exit(1);
  });
}

module.exports = {
  checkPortFree,
  probeHttp,
  probeRedisPing,
  probeTcp,
  resolvePnpmCommand,
  runDoctorChecks,
};
