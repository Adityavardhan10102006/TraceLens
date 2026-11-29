#!/usr/bin/env node

/**
 * TraceLens Local Development Process Stopper.
 *
 * Terminates dangling development servers running on configured API (8000) and Web (3000) ports.
 */

const { execSync } = require("child_process");

const PORTS = [8000, 3000];

function stopPort(port) {
  const isWin = process.platform === "win32";

  try {
    if (isWin) {
      // Find PID using netstat
      const output = execSync(`netstat -ano | findstr :${port} | findstr LISTENING`, {
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
      });

      const lines = output.trim().split("\n");
      const pids = new Set();

      for (const line of lines) {
        const parts = line.trim().split(/\s+/);
        const pid = parts[parts.length - 1];
        if (pid && pid !== "0" && !isNaN(Number(pid))) {
          pids.add(pid);
        }
      }

      for (const pid of pids) {
        console.log(`Terminating process on port ${port} (PID: ${pid})...`);
        execSync(`taskkill /F /PID ${pid}`, { stdio: "ignore" });
        console.log(`✓ Process ${pid} on port ${port} stopped.`);
      }

      if (pids.size === 0) {
        console.log(`No active listener on port ${port}.`);
      }
    } else {
      execSync(`lsof -ti:${port} | xargs kill -9`, { stdio: "ignore" });
      console.log(`✓ Stopped listeners on port ${port}.`);
    }
  } catch (err) {
    console.log(`Port ${port} is already free.`);
  }
}

console.log("Stopping TraceLens development processes...");
for (const port of PORTS) {
  stopPort(port);
}
console.log("Done.");
