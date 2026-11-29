/**
 * Verification script for TraceLens local development servers.
 * Tests independent startup of backend and frontend, and concurrent execution.
 */

const { spawn, execSync } = require("child_process");
const http = require("http");

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function probeHttp(url) {
  return new Promise((resolve, reject) => {
    const req = http.get(url, { timeout: 3000 }, (res) => {
      let data = "";
      res.on("data", (chunk) => (data += chunk));
      res.on("end", () => {
        resolve({
          status: res.statusCode,
          headers: res.headers,
          body: data,
        });
      });
    });
    req.on("error", reject);
    req.on("timeout", () => {
      req.destroy();
      reject(new Error("Timeout"));
    });
  });
}

function stopAll() {
  try {
    execSync("node scripts/stop.js", { stdio: "inherit" });
  } catch (e) {
    // ignore
  }
}

async function testBackend() {
  console.log("\n[1/3] Testing Independent FastAPI Backend Startup...");
  const proc = spawn(
    "python",
    ["-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--port", "8000"],
    { stdio: "ignore", shell: true }
  );

  let success = false;
  for (let i = 0; i < 15; i++) {
    await sleep(500);
    try {
      const res = await probeHttp("http://localhost:8000/readyz");
      if (res.status === 200) {
        console.log("✓ Backend responding on /readyz (HTTP 200)");
        console.log("  Payload:", JSON.parse(res.body).status);
        console.log("  X-Request-ID:", res.headers["x-request-id"]);
        success = true;
        break;
      }
    } catch (e) {}
  }

  stopAll();
  if (!success) throw new Error("Backend failed to start");
}

async function testFrontend() {
  console.log("\n[2/3] Testing Independent Next.js Frontend Startup...");
  const proc = spawn(
    "node_modules\\.bin\\next.cmd",
    ["start", "-p", "3000"],
    { cwd: "apps/web", stdio: "ignore", shell: true }
  );

  let success = false;
  for (let i = 0; i < 15; i++) {
    await sleep(500);
    try {
      const res = await probeHttp("http://localhost:3000");
      if (res.status === 200) {
        console.log("✓ Frontend responding on http://localhost:3000 (HTTP 200)");
        console.log("  Snippet:", res.body.substring(0, 100));
        success = true;
        break;
      }
    } catch (e) {}
  }

  stopAll();
  if (!success) throw new Error("Frontend failed to start");
}

async function testConcurrently() {
  console.log("\n[3/3] Testing Concurrent Startup (pnpm run dev)...");
  const proc = spawn("cmd.exe", ["/c", "pnpm run dev"], {
    stdio: "pipe",
  });

  proc.stdout.on("data", (d) => {
    // optional debug
  });
  proc.stderr.on("data", (d) => {
    // optional debug
  });

  let backendOk = false;
  let frontendOk = false;

  for (let i = 0; i < 30; i++) {
    await sleep(500);
    if (!backendOk) {
      try {
        const bRes = await probeHttp("http://localhost:8000/healthz");
        if (bRes.status === 200) {
          backendOk = true;
          console.log("✓ Concurrent Backend is ONLINE (/healthz HTTP 200)");
        }
      } catch (e) {}
    }
    if (!frontendOk) {
      try {
        const fRes = await probeHttp("http://localhost:3000");
        if (fRes.status === 200) {
          frontendOk = true;
          console.log("✓ Concurrent Frontend is ONLINE (http://localhost:3000 HTTP 200)");
        }
      } catch (e) {}
    }
    if (backendOk && frontendOk) break;
  }

  stopAll();
  try {
    proc.kill("SIGTERM");
  } catch (e) {}

  if (!backendOk || !frontendOk) {
    throw new Error(`Concurrent start check failed: backend=${backendOk}, frontend=${frontendOk}`);
  }
  console.log("✓ Both services successfully running and responding concurrently!\n");
}

async function run() {
  try {
    stopAll();
    await testBackend();
    await testFrontend();
    await testConcurrently();
    console.log("==================================================");
    console.log("  ALL LOCAL DEVELOPMENT STARTUP CHECKS PASSED!    ");
    console.log("==================================================");
  } catch (err) {
    console.error("Test failed:", err.message);
    stopAll();
    process.exit(1);
  }
}

run();
