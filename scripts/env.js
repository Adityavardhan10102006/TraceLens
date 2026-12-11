"use strict";

/**
 * TraceLens Native Environment Loader, Validator & Secret Redactor.
 *
 * Centralizes .env parsing, service endpoint resolution, production
 * validation, and log secret masking for the Node.js operational CLI.
 */

const fs = require("fs");
const path = require("path");

const DEV_DEFAULT_SECRET = "dev-insecure-secret-key-change-in-production-min32chars";

function parseEnvFile(content) {
  const parsed = {};
  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eqIdx = line.indexOf("=");
    if (eqIdx <= 0) continue;
    const key = line.slice(0, eqIdx).trim();
    let val = line.slice(eqIdx + 1).trim();
    if (
      (val.startsWith('"') && val.endsWith('"')) ||
      (val.startsWith("'") && val.endsWith("'"))
    ) {
      val = val.slice(1, -1);
    }
    parsed[key] = val;
  }
  return parsed;
}

function loadEnv(rootDir = path.resolve(__dirname, "..")) {
  const envPath = path.join(rootDir, ".env");
  const env = { ...process.env };
  let envFilePresent = false;

  if (fs.existsSync(envPath)) {
    envFilePresent = true;
    const fileVars = parseEnvFile(fs.readFileSync(envPath, "utf8"));
    for (const [k, v] of Object.entries(fileVars)) {
      if (env[k] === undefined) {
        env[k] = v;
      }
    }
  }

  return { env, envFilePresent, envPath, rootDir };
}

function parseUrlSafe(raw, fallback) {
  try {
    return new URL(raw);
  } catch {
    return new URL(fallback);
  }
}

function resolveRuntimeConfig(env) {
  const envName = (env.TRACELENS_ENV || "development").toLowerCase();
  const isProduction = envName === "production";
  const apiHost = env.TRACELENS_API_HOST || "0.0.0.0";
  const apiPort = Number(env.TRACELENS_API_PORT || 8000);
  const webPort = Number(env.PORT || 3000);

  const pgHost = env.POSTGRES_HOST || "localhost";
  const pgPort = Number(env.POSTGRES_PORT || 5432);
  const pgDb = env.POSTGRES_DB || "tracelens";
  const pgUser = env.POSTGRES_USER || "tracelens";
  const pgPassword = env.POSTGRES_PASSWORD || "tracelens_dev_password";

  let databaseUrl = env.DATABASE_URL || "";
  let parsedPg = { host: pgHost, port: pgPort, db: pgDb, user: pgUser, password: pgPassword };
  if (databaseUrl) {
    const normalized = databaseUrl.replace(/^postgresql\+\w+:\/\//, "postgresql://");
    const u = parseUrlSafe(normalized, `postgresql://${pgUser}@${pgHost}:${pgPort}/${pgDb}`);
    parsedPg = {
      host: u.hostname || pgHost,
      port: Number(u.port || pgPort),
      db: (u.pathname || `/${pgDb}`).replace(/^\//, "") || pgDb,
      user: decodeURIComponent(u.username || pgUser),
      password: decodeURIComponent(u.password || pgPassword),
    };
  } else {
    databaseUrl = `postgresql+asyncpg://${pgUser}:${pgPassword}@${pgHost}:${pgPort}/${pgDb}`;
  }

  const chHost = env.CLICKHOUSE_HOST || "localhost";
  const chPort = Number(env.CLICKHOUSE_PORT || 8123);
  const chDb = env.CLICKHOUSE_DB || "tracelens";
  const chUser = env.CLICKHOUSE_USER || "default";
  const chPassword = env.CLICKHOUSE_PASSWORD || "";
  const chSecure = String(env.CLICKHOUSE_SECURE || "false").toLowerCase() === "true";

  const redisUrl = env.REDIS_URL || "redis://localhost:6379/0";
  const parsedRedis = parseUrlSafe(redisUrl, "redis://localhost:6379/0");

  const otelEndpoint = (env.OTEL_EXPORTER_OTLP_ENDPOINT || "http://localhost:4318").replace(
    /\/+$/,
    ""
  );
  const parsedOtel = parseUrlSafe(otelEndpoint, "http://localhost:4318");

  return {
    envName,
    isProduction,
    apiHost,
    apiPort,
    webPort,
    apiLocalUrl: `http://127.0.0.1:${apiPort}`,
    webLocalUrl: `http://127.0.0.1:${webPort}`,
    publicApiUrl: env.NEXT_PUBLIC_API_URL || `http://localhost:${apiPort}`,
    databaseUrl,
    postgres: parsedPg,
    clickhouse: {
      host: chHost,
      port: chPort,
      db: chDb,
      user: chUser,
      password: chPassword,
      secure: chSecure,
      httpUrl: `${chSecure ? "https" : "http"}://${chHost}:${chPort}`,
    },
    redis: {
      url: redisUrl,
      host: parsedRedis.hostname || "localhost",
      port: Number(parsedRedis.port || 6379),
    },
    otel: {
      endpoint: otelEndpoint,
      host: parsedOtel.hostname || "localhost",
      port: Number(parsedOtel.port || 4318),
    },
    ai: {
      enabled: String(env.TRACELENS_AI_ENABLED || "false").toLowerCase() === "true",
      provider: env.TRACELENS_AI_PROVIDER || "mock",
      model: env.TRACELENS_AI_MODEL || "mock-model",
      hasApiKey: Boolean((env.TRACELENS_AI_API_KEY || "").trim()),
    },
    workerTickSeconds: Number(env.TRACELENS_WORKER_TICK_SECONDS || 15),
  };
}

function validateConfig(config, env, { requireProduction = false } = {}) {
  const errors = [];
  const warnings = [];

  if (!Number.isInteger(config.apiPort) || config.apiPort < 1 || config.apiPort > 65535) {
    errors.push(`Invalid TRACELENS_API_PORT: ${config.apiPort}`);
  }
  if (!Number.isInteger(config.webPort) || config.webPort < 1 || config.webPort > 65535) {
    errors.push(`Invalid PORT for web UI: ${config.webPort}`);
  }
  if (config.databaseUrl.startsWith("sqlite")) {
    const msg = "DATABASE_URL is set to SQLite; PostgreSQL 16 is required for TraceLens runtime.";
    if (requireProduction || config.isProduction) errors.push(msg);
    else warnings.push(msg);
  }

  const secretKey = env.TRACELENS_SECRET_KEY || DEV_DEFAULT_SECRET;
  if (requireProduction || config.isProduction) {
    if (secretKey === DEV_DEFAULT_SECRET || secretKey.length < 32) {
      errors.push("TRACELENS_SECRET_KEY must be a non-default secret of at least 32 characters in production.");
    }
    if (!env.TRACELENS_CORS_ORIGINS) {
      warnings.push("TRACELENS_CORS_ORIGINS is not explicitly set for production.");
    }
  }

  if (config.ai.enabled && config.ai.provider !== "mock" && !config.ai.hasApiKey) {
    errors.push(`TRACELENS_AI_ENABLED=true with provider '${config.ai.provider}' requires TRACELENS_AI_API_KEY.`);
  }

  return { valid: errors.length === 0, errors, warnings };
}

function redactSecrets(text, env) {
  if (!text) return text;
  let out = String(text);
  const secretKeys = [
    "TRACELENS_SECRET_KEY",
    "POSTGRES_PASSWORD",
    "CLICKHOUSE_PASSWORD",
    "REDIS_PASSWORD",
    "TRACELENS_AI_API_KEY",
    "TRACELENS_INGESTION_KEY",
  ];
  for (const key of secretKeys) {
    const val = env[key];
    if (val && val.length >= 6) {
      out = out.split(val).join("[REDACTED]");
    }
  }
  out = out.replace(/(Bearer\s+)[A-Za-z0-9._\-]+/gi, "$1[REDACTED]");
  out = out.replace(/(:\/\/[^:\s/]+:)[^@\s/]+(@)/g, "$1[REDACTED]$2");
  return out;
}

module.exports = {
  DEV_DEFAULT_SECRET,
  loadEnv,
  parseEnvFile,
  redactSecrets,
  resolveRuntimeConfig,
  validateConfig,
};
