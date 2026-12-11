"use strict";

/**
 * TraceLens Native Infrastructure Discovery & Lifecycle Manager (Docker-Free).
 *
 * Detects locally installed PostgreSQL, ClickHouse, Redis, and OpenTelemetry Collector
 * binaries or external endpoints, provides guided Windows/Linux provisioning, and manages
 * local native infrastructure processes via .tracelens/infra-pids.json.
 */

const fs = require("fs");
const path = require("path");
const { spawn, spawnSync } = require("child_process");

const { loadEnv, resolveRuntimeConfig } = require("./env");

const ROOT_DIR = path.resolve(__dirname, "..");
const RUNTIME_DIR = path.join(ROOT_DIR, ".tracelens");
const INFRA_PIDS_FILE = path.join(RUNTIME_DIR, "infra-pids.json");

function isWin() {
  return process.platform === "win32";
}

function findExecutable(candidates, extraDirs = []) {
  const pathDirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  const searchDirs = [...pathDirs, ...extraDirs];

  for (const name of candidates) {
    const extList = isWin() && !name.endsWith(".exe") ? [".exe", ".cmd", ""] : [""];
    for (const dir of searchDirs) {
      for (const ext of extList) {
        const full = path.join(dir, `${name}${ext}`);
        try {
          if (fs.existsSync(full) && fs.statSync(full).isFile()) {
            return full;
          }
        } catch {
          // Ignore inaccessible paths
        }
      }
    }
  }
  return null;
}

function getProgramFilesDirs(subpath) {
  if (!isWin()) return [];
  const bases = [
    process.env.ProgramFiles,
    process.env["ProgramFiles(x86)"],
    process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, "Programs") : null,
    "C:\\",
  ].filter(Boolean);

  const dirs = [];
  for (const base of bases) {
    const target = path.join(base, subpath);
    try {
      if (fs.existsSync(target)) {
        dirs.push(target);
        for (const entry of fs.readdirSync(target, { withFileTypes: true })) {
          if (entry.isDirectory()) {
            dirs.push(path.join(target, entry.name, "bin"));
            dirs.push(path.join(target, entry.name));
          }
        }
      }
    } catch {
      // Ignore permission errors
    }
  }
  return dirs;
}

function getBinaryVersion(binPath, args = ["--version"]) {
  if (!binPath) return null;
  try {
    const res = spawnSync(binPath, args, {
      encoding: "utf8",
      shell: false,
      timeout: 3000,
      stdio: ["ignore", "pipe", "pipe"],
    });
    if (res.status === 0 && res.stdout) {
      return res.stdout.trim().split(/\r?\n/)[0];
    }
  } catch {
    // Ignore version probe errors
  }
  return null;
}

function isLocalHost(host) {
  return ["localhost", "127.0.0.1", "::1", "0.0.0.0"].includes((host || "").toLowerCase());
}

function detectWslClickHouse() {
  if (!isWin()) return { available: false, executable: null };
  const wslBin = findExecutable(["wsl"]);
  if (!wslBin) return { available: false, executable: null };
  try {
    const res = spawnSync(wslBin, ["which", "clickhouse-server"], {
      encoding: "utf8",
      shell: false,
      timeout: 3000,
      stdio: ["ignore", "pipe", "pipe"],
    });
    if (res.status === 0 && res.stdout.trim()) {
      return { available: true, executable: `wsl:${res.stdout.trim()}` };
    }
  } catch {
    // Ignore when no WSL2 distro is installed
  }
  return { available: false, executable: null };
}

function ensureLocalPostgresDataDir({ initdbBin, dataDir, user }) {
  const versionFile = path.join(dataDir, "PG_VERSION");
  if (fs.existsSync(versionFile)) {
    return { initialized: false, alreadyExists: true };
  }
  if (!initdbBin) {
    return { initialized: false, alreadyExists: false, error: "initdb executable not found" };
  }
  fs.mkdirSync(dataDir, { recursive: true });
  const res = spawnSync(
    initdbBin,
    ["-D", dataDir, "-U", user, "-E", "UTF8", "--auth=trust"],
    { encoding: "utf8", shell: false, stdio: ["ignore", "pipe", "pipe"] }
  );
  if (res.status !== 0) {
    return { initialized: false, alreadyExists: false, error: (res.stderr || res.stdout || "").trim() };
  }
  return { initialized: true, alreadyExists: false };
}

function detectInfrastructure(config) {
  const pgDirs = getProgramFilesDirs("PostgreSQL");
  const pgBin = findExecutable(["pg_ctl", "psql"], pgDirs);
  const initdbBin = findExecutable(["initdb"], pgDirs);
  const pgCtlBin = findExecutable(["pg_ctl"], pgDirs);
  const nativeChBin = findExecutable(
    ["clickhouse-server", "clickhouse-client", "clickhouse"],
    getProgramFilesDirs("ClickHouse")
  );
  const wslCh = !nativeChBin ? detectWslClickHouse() : { available: false, executable: null };
  const chBin = nativeChBin || wslCh.executable;
  const redisBin = findExecutable(
    ["redis-server", "memurai"],
    [...getProgramFilesDirs("Redis"), ...getProgramFilesDirs("Memurai")]
  );
  const otelBin = findExecutable(
    ["otelcol-contrib", "otelcol"],
    getProgramFilesDirs("OpenTelemetry Collector")
  );

  return {
    postgres: {
      name: "PostgreSQL 16",
      host: config.postgres.host,
      port: config.postgres.port,
      external: !isLocalHost(config.postgres.host),
      executable: pgBin,
      pgCtlBin,
      initdbBin,
      version: getBinaryVersion(pgBin),
      installHint: isWin()
        ? "winget install PostgreSQL.PostgreSQL.16 (or set DATABASE_URL to an external PostgreSQL 16 instance)"
        : "Install postgresql-16 via apt/brew or set DATABASE_URL",
    },
    clickhouse: {
      name: "ClickHouse 24",
      host: config.clickhouse.host,
      port: config.clickhouse.port,
      external: !isLocalHost(config.clickhouse.host),
      executable: chBin,
      wsl2: wslCh.available,
      version: nativeChBin ? getBinaryVersion(nativeChBin) : wslCh.available ? "WSL2 clickhouse-server" : null,
      installHint: isWin()
        ? "Run ClickHouse 24 in WSL2 (Ubuntu) or set CLICKHOUSE_HOST/CLICKHOUSE_PORT to an external ClickHouse instance (ClickHouse has no native Win64 server binary)"
        : "Install clickhouse-server 24 via apt/tarball or set CLICKHOUSE_HOST",
    },
    redis: {
      name: "Redis 7",
      host: config.redis.host,
      port: config.redis.port,
      external: !isLocalHost(config.redis.host),
      executable: redisBin,
      version: getBinaryVersion(redisBin),
      installHint: isWin()
        ? "winget install Redis.Redis (or Memurai / WSL2 / external REDIS_URL)"
        : "Install redis-server 7 via apt/brew or set REDIS_URL",
    },
    otel: {
      name: "OpenTelemetry Collector",
      host: config.otel.host,
      port: config.otel.port,
      external: !isLocalHost(config.otel.host),
      executable: otelBin,
      version: getBinaryVersion(otelBin, ["--version"]),
      installHint: isWin()
        ? "Download otelcol-contrib_windows_amd64.tar.gz from open-telemetry/opentelemetry-collector-releases and place otelcol-contrib.exe in PATH"
        : "Install otelcol-contrib binary and run with --config=collector/config/otel-collector-config.yaml",
    },
  };
}

function readInfraPids() {
  if (!fs.existsSync(INFRA_PIDS_FILE)) return [];
  try {
    const data = JSON.parse(fs.readFileSync(INFRA_PIDS_FILE, "utf8"));
    return Array.isArray(data.processes) ? data.processes : [];
  } catch {
    return [];
  }
}

function saveInfraPids(processes) {
  fs.mkdirSync(RUNTIME_DIR, { recursive: true });
  fs.writeFileSync(
    INFRA_PIDS_FILE,
    JSON.stringify({ updatedAt: new Date().toISOString(), processes }, null, 2)
  );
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

function cleanupStaleInfraPids() {
  const current = readInfraPids();
  const active = current.filter((p) => isPidAlive(p.pid));
  if (active.length !== current.length) {
    if (active.length === 0 && fs.existsSync(INFRA_PIDS_FILE)) {
      fs.unlinkSync(INFRA_PIDS_FILE);
    } else {
      saveInfraPids(active);
    }
  }
  return active;
}

function runSetup(rootDir = ROOT_DIR) {
  const envExample = path.join(rootDir, ".env.example");
  const envTarget = path.join(rootDir, ".env");
  let createdEnv = false;

  if (!fs.existsSync(envTarget) && fs.existsSync(envExample)) {
    fs.copyFileSync(envExample, envTarget);
    createdEnv = true;
  }

  fs.mkdirSync(path.join(rootDir, ".tracelens"), { recursive: true });
  fs.mkdirSync(path.join(rootDir, "backups"), { recursive: true });

  const { env } = loadEnv(rootDir);
  const config = resolveRuntimeConfig(env);
  const infra = detectInfrastructure(config);

  return {
    createdEnv,
    envPath: envTarget,
    infra,
  };
}

function printInfraInstallGuidance(config, infra, applyWinget = false) {
  console.log("TraceLens Native Infrastructure Provisioning");
  console.log("=".repeat(72));
  for (const [key, item] of Object.entries(infra)) {
    const state = item.executable
      ? `INSTALLED (${item.executable}${item.version ? `, ${item.version}` : ""})`
      : item.external
      ? `EXTERNAL (${item.host}:${item.port})`
      : "MISSING";
    console.log(`- ${item.name.padEnd(26)} ${state}`);
    if (!item.executable && !item.external) {
      console.log(`  Install: ${item.installHint}`);
    }
  }

  if (applyWinget && isWin()) {
    console.log("\nAttempting winget installation for missing Windows-native packages...");
    const packages = [];
    if (!infra.postgres.executable && !infra.postgres.external) packages.push("PostgreSQL.PostgreSQL.16");
    if (!infra.redis.executable && !infra.redis.external) packages.push("Redis.Redis");
    for (const pkg of packages) {
      console.log(`Running: winget install --id ${pkg} -e --accept-source-agreements --accept-package-agreements`);
      spawnSync(
        "winget",
        ["install", "--id", pkg, "-e", "--accept-source-agreements", "--accept-package-agreements"],
        { stdio: "inherit", shell: false }
      );
    }
  }
}

async function startLocalInfra({ probeTcp, probeHttp, probeRedisPing }) {
  const { env } = loadEnv(ROOT_DIR);
  const config = resolveRuntimeConfig(env);
  const infra = detectInfrastructure(config);
  const tracked = cleanupStaleInfraPids();
  const started = [...tracked];

  // Check & start PostgreSQL if pg_ctl exists and port is offline
  const pgProbe = await probeTcp(config.postgres.host, config.postgres.port);
  if (!pgProbe.ok && !infra.postgres.external && infra.postgres.pgCtlBin) {
    const dataDir = path.join(RUNTIME_DIR, "pgdata");
    const initRes = ensureLocalPostgresDataDir({
      initdbBin: infra.postgres.initdbBin,
      dataDir,
      user: config.postgres.user,
    });
    if (initRes.error) {
      console.error(`[WARN] PostgreSQL initdb failed: ${initRes.error}`);
    } else {
      const logFile = path.join(RUNTIME_DIR, "postgres.log");
      const startRes = spawnSync(
        infra.postgres.pgCtlBin,
        ["-D", dataDir, "-l", logFile, "-o", `-p ${config.postgres.port}`, "start"],
        { encoding: "utf8", shell: false }
      );
      if (startRes.status === 0) {
        started.push({
          name: "postgres",
          type: "pg_ctl",
          dataDir,
          pgCtlBin: infra.postgres.pgCtlBin,
          port: config.postgres.port,
        });
        console.log(`✓ Started native PostgreSQL on port ${config.postgres.port}`);
      }
    }
  }

  // Check & start WSL2 ClickHouse if available and port is offline
  const chProbe = await probeHttp(`${config.clickhouse.httpUrl}/ping`);
  if (!chProbe.ok && !infra.clickhouse.external && infra.clickhouse.wsl2) {
    const wslRes = spawnSync("wsl", ["service", "clickhouse-server", "start"], {
      encoding: "utf8",
      shell: false,
    });
    if (wslRes.status === 0) {
      console.log(`✓ Started ClickHouse 24 via WSL2 on port ${config.clickhouse.port}`);
    }
  }

  // Check & start Redis if local binary exists and port is offline
  const redisProbe = await probeRedisPing(config.redis.host, config.redis.port);
  if (!redisProbe.ok && !infra.redis.external && infra.redis.executable) {
    const child = spawn(infra.redis.executable, ["--port", String(config.redis.port)], {
      detached: true,
      stdio: "ignore",
      shell: false,
    });
    child.unref();
    started.push({ name: "redis", pid: child.pid, port: config.redis.port });
    console.log(`✓ Started native Redis (PID ${child.pid}) on port ${config.redis.port}`);
  }

  // Check & start OTel Collector if local binary exists and port is offline
  const otelProbe = await probeTcp(config.otel.host, config.otel.port);
  if (!otelProbe.ok && !infra.otel.external && infra.otel.executable) {
    const cfgPath = path.join(ROOT_DIR, "collector", "config", "otel-collector-config.yaml");
    const child = spawn(infra.otel.executable, [`--config=${cfgPath}`], {
      cwd: ROOT_DIR,
      env,
      detached: true,
      stdio: "ignore",
      shell: false,
    });
    child.unref();
    started.push({ name: "otel-collector", pid: child.pid, port: config.otel.port });
    console.log(`✓ Started native OTel Collector (PID ${child.pid}) on port ${config.otel.port}`);
  }

  saveInfraPids(started);

  // Report final status honestly
  const [pgCheck, chCheck, redCheck, otCheck] = await Promise.all([
    probeTcp(config.postgres.host, config.postgres.port),
    probeHttp(`${config.clickhouse.httpUrl}/ping`),
    probeRedisPing(config.redis.host, config.redis.port),
    probeTcp(config.otel.host, config.otel.port),
  ]);

  const missing = [];
  if (!pgCheck.ok) missing.push(`PostgreSQL (${config.postgres.host}:${config.postgres.port})`);
  if (!chCheck.ok) missing.push(`ClickHouse (${config.clickhouse.host}:${config.clickhouse.port})`);
  if (!redCheck.ok) missing.push(`Redis (${config.redis.host}:${config.redis.port})`);

  if (missing.length > 0) {
    console.error(`[WARN] Infrastructure services still unreachable: ${missing.join(", ")}`);
    console.error("Run 'pnpm tracelens infra install' for provisioning instructions.");
    return false;
  }
  if (!otCheck.ok) {
    console.warn(`[WARN] OpenTelemetry Collector not listening on ${config.otel.host}:${config.otel.port}`);
  }
  return true;
}

function stopLocalInfra() {
  const active = cleanupStaleInfraPids();
  const entries = readInfraPids();
  for (const proc of entries) {
    if (proc.type === "pg_ctl" && proc.pgCtlBin && proc.dataDir) {
      spawnSync(proc.pgCtlBin, ["-D", proc.dataDir, "stop", "-m", "fast"], {
        stdio: "ignore",
        shell: false,
      });
      console.log(`✓ Stopped native PostgreSQL (${proc.dataDir})`);
      continue;
    }
    if (!isPidAlive(proc.pid)) continue;
    if (isWin()) {
      spawnSync("taskkill", ["/PID", String(proc.pid), "/T", "/F"], { stdio: "ignore", shell: false });
    } else {
      try {
        process.kill(proc.pid, "SIGTERM");
      } catch {
        // Ignore already-stopped processes
      }
    }
    console.log(`✓ Stopped native ${proc.name} (PID ${proc.pid})`);
  }
  if (fs.existsSync(INFRA_PIDS_FILE)) {
    fs.unlinkSync(INFRA_PIDS_FILE);
  }
  if (active.length === 0 && entries.length === 0) {
    console.log("No TraceLens-managed local infrastructure processes running.");
  }
}

module.exports = {
  cleanupStaleInfraPids,
  detectInfrastructure,
  detectWslClickHouse,
  ensureLocalPostgresDataDir,
  findExecutable,
  isLocalHost,
  printInfraInstallGuidance,
  runSetup,
  startLocalInfra,
  stopLocalInfra,
};
