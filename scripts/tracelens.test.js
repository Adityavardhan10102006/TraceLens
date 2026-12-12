"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const {
  DEV_DEFAULT_SECRET,
  parseEnvFile,
  redactSecrets,
  resolveRuntimeConfig,
  validateConfig,
} = require("./env");
const {
  detectInfrastructure,
  ensureLocalPostgresDataDir,
  isLocalHost,
  runSetup,
} = require("./infra");
const { checkPortFree, probeRedisPing, runDoctorChecks } = require("./tracelens");

test("parseEnvFile parses quotes, comments, and values", () => {
  const parsed = parseEnvFile(`
# Comment line
TRACELENS_ENV=production
POSTGRES_PASSWORD="super-secret-password"
CLICKHOUSE_DB='tracelens_prod'
EMPTY_KEY=
`);
  assert.equal(parsed.TRACELENS_ENV, "production");
  assert.equal(parsed.POSTGRES_PASSWORD, "super-secret-password");
  assert.equal(parsed.CLICKHOUSE_DB, "tracelens_prod");
  assert.equal(parsed.EMPTY_KEY, "");
});

test("validateConfig rejects insecure defaults and sqlite in production", () => {
  const env = {
    TRACELENS_ENV: "production",
    TRACELENS_SECRET_KEY: DEV_DEFAULT_SECRET,
    DATABASE_URL: "sqlite+aiosqlite:///./dev.db",
    TRACELENS_AI_ENABLED: "true",
    TRACELENS_AI_PROVIDER: "openai",
    TRACELENS_AI_API_KEY: "",
  };
  const config = resolveRuntimeConfig(env);
  const res = validateConfig(config, env, { requireProduction: true });
  assert.equal(res.valid, false);
  assert.ok(res.errors.some((e) => e.includes("TRACELENS_SECRET_KEY")));
  assert.ok(res.errors.some((e) => e.includes("SQLite")));
  assert.ok(res.errors.some((e) => e.includes("TRACELENS_AI_API_KEY")));
});

test("redactSecrets masks credentials, bearer tokens, and DB URIs", () => {
  const env = {
    POSTGRES_PASSWORD: "pg_secret_password_123",
    TRACELENS_AI_API_KEY: "sk-live-abcdef123456",
  };
  const line =
    "Connecting postgresql+asyncpg://tracelens:pg_secret_password_123@localhost:5432/tracelens with Bearer tok_999 and sk-live-abcdef123456";
  const cleaned = redactSecrets(line, env);
  assert.equal(cleaned.includes("pg_secret_password_123"), false);
  assert.equal(cleaned.includes("sk-live-abcdef123456"), false);
  assert.equal(cleaned.includes("tok_999"), false);
  assert.ok(cleaned.includes("[REDACTED]"));
});

test("checkPortFree detects occupied and free ports", async () => {
  const srv = net.createServer();
  await new Promise((resolve) => srv.listen(0, "127.0.0.1", resolve));
  const { port } = srv.address();
  assert.equal(await checkPortFree(port, "127.0.0.1"), false);
  await new Promise((resolve) => srv.close(resolve));
  assert.equal(await checkPortFree(port, "127.0.0.1"), true);
});

test("probeRedisPing speaks RESP2 PING and fails cleanly when offline", async () => {
  const srv = net.createServer((socket) => {
    socket.on("data", (buf) => {
      if (buf.toString("utf8").includes("PING")) {
        socket.write("+PONG\r\n");
      }
    });
  });
  await new Promise((resolve) => srv.listen(0, "127.0.0.1", resolve));
  const { port } = srv.address();
  const okRes = await probeRedisPing("127.0.0.1", port);
  assert.equal(okRes.ok, true);
  assert.equal(okRes.message, "PONG");
  await new Promise((resolve) => srv.close(resolve));

  const failRes = await probeRedisPing("127.0.0.1", port);
  assert.equal(failRes.ok, false);
});

test("runDoctorChecks returns structured PASS/FAIL/WARNING/NOT CONFIGURED/BLOCKED statuses", async () => {
  const checks = await runDoctorChecks();
  assert.ok(Array.isArray(checks) && checks.length >= 8);
  const validStatuses = new Set(["PASS", "FAIL", "WARNING", "NOT CONFIGURED", "BLOCKED"]);
  for (const c of checks) {
    assert.ok(validStatuses.has(c.status), `Unexpected status ${c.status}`);
    assert.ok(c.name && c.detail);
  }
  const nodeCheck = checks.find((c) => c.name === "Node.js Runtime");
  assert.equal(nodeCheck.status, "PASS");
});

test("detectInfrastructure identifies local vs external service endpoints", () => {
  const config = resolveRuntimeConfig({
    DATABASE_URL: "postgresql+asyncpg://user:pass@db.example.internal:5432/tracelens",
    CLICKHOUSE_HOST: "localhost",
    REDIS_URL: "redis://redis.example.internal:6379/0",
  });
  const infra = detectInfrastructure(config);
  assert.equal(infra.postgres.external, true);
  assert.equal(infra.clickhouse.external, false);
  assert.equal(infra.redis.external, true);
  assert.equal(isLocalHost("127.0.0.1"), true);
  assert.equal(isLocalHost("db.example.internal"), false);
});

test("runSetup creates .env from .env.example without overwriting existing .env", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "tracelens-setup-"));
  try {
    fs.writeFileSync(path.join(tmpDir, ".env.example"), "TRACELENS_ENV=development\n");
    const first = runSetup(tmpDir);
    assert.equal(first.createdEnv, true);
    assert.equal(fs.existsSync(path.join(tmpDir, ".tracelens")), true);
    assert.equal(fs.existsSync(path.join(tmpDir, "backups")), true);

    fs.writeFileSync(path.join(tmpDir, ".env"), "TRACELENS_ENV=staging\n");
    const second = runSetup(tmpDir);
    assert.equal(second.createdEnv, false);
    assert.equal(fs.readFileSync(path.join(tmpDir, ".env"), "utf8"), "TRACELENS_ENV=staging\n");
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("ensureLocalPostgresDataDir preserves existing PG_VERSION directory", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "tracelens-pg-"));
  try {
    fs.writeFileSync(path.join(tmpDir, "PG_VERSION"), "16\n");
    const res = ensureLocalPostgresDataDir({
      initdbBin: null,
      dataDir: tmpDir,
      user: "tracelens",
    });
    assert.equal(res.alreadyExists, true);
    assert.equal(res.initialized, false);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
