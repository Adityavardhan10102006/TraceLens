#!/usr/bin/env node

/**
 * TraceLens Local Development Service Monitor.
 *
 * Checks connectivity and health across all native or containerized infrastructure services.
 */

const http = require("http");
const net = require("net");

const SERVICES = [
  {
    name: "FastAPI Backend (API)",
    type: "http",
    host: "localhost",
    port: 8000,
    path: "/healthz",
  },
  {
    name: "Next.js Frontend (Web)",
    type: "http",
    host: "localhost",
    port: 3000,
    path: "/",
  },
  {
    name: "PostgreSQL Database",
    type: "tcp",
    host: "localhost",
    port: 5432,
  },
  {
    name: "ClickHouse Server",
    type: "http",
    host: "localhost",
    port: 8123,
    path: "/ping",
  },
  {
    name: "Redis Queue & Cache",
    type: "tcp",
    host: "localhost",
    port: 6379,
  },
  {
    name: "OpenTelemetry Collector (HTTP)",
    type: "tcp",
    host: "localhost",
    port: 4318,
  },
];

function checkTcpService(service) {
  return new Promise((resolve) => {
    const start = Date.now();
    const socket = new net.Socket();
    socket.setTimeout(1500);

    socket.on("connect", () => {
      const latency = Date.now() - start;
      socket.destroy();
      resolve({ ...service, status: "ONLINE", latency: `${latency}ms` });
    });

    socket.on("timeout", () => {
      socket.destroy();
      resolve({ ...service, status: "TIMEOUT", latency: "-" });
    });

    socket.on("error", () => {
      resolve({ ...service, status: "OFFLINE", latency: "-" });
    });

    socket.connect(service.port, service.host);
  });
}

function checkHttpService(service) {
  return new Promise((resolve) => {
    const start = Date.now();
    const req = http.get(
      {
        host: service.host,
        port: service.port,
        path: service.path || "/",
        timeout: 1500,
      },
      (res) => {
        const latency = Date.now() - start;
        const isOk = res.statusCode >= 200 && res.statusCode < 400;
        resolve({
          ...service,
          status: isOk ? "ONLINE" : `HTTP ${res.statusCode}`,
          latency: `${latency}ms`,
        });
      }
    );

    req.on("timeout", () => {
      req.destroy();
      resolve({ ...service, status: "TIMEOUT", latency: "-" });
    });

    req.on("error", () => {
      resolve({ ...service, status: "OFFLINE", latency: "-" });
    });
  });
}

async function main() {
  console.log("\n=======================================================");
  console.log("   TraceLens Local Development Service Monitor");
  console.log("=======================================================\n");

  const results = await Promise.all(
    SERVICES.map((s) => (s.type === "http" ? checkHttpService(s) : checkTcpService(s)))
  );

  console.log(
    "Service Name".padEnd(34) +
      "Port".padEnd(8) +
      "Status".padEnd(14) +
      "Latency"
  );
  console.log("-".repeat(66));

  for (const r of results) {
    const color =
      r.status === "ONLINE"
        ? "\x1b[32m"
        : r.status === "OFFLINE"
        ? "\x1b[31m"
        : "\x1b[33m";
    const reset = "\x1b[0m";

    console.log(
      r.name.padEnd(34) +
        String(r.port).padEnd(8) +
        `${color}${r.status.padEnd(14)}${reset}` +
        r.latency
    );
  }

  console.log("\nLegend:");
  console.log("  ONLINE  - Service is accepting connections");
  console.log("  OFFLINE - Service is not running on configured port\n");
}

main();
