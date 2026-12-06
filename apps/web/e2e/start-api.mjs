import { spawn } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const apiDir = resolve(dirname(fileURLToPath(import.meta.url)), "../../../services/api");
// A fixed path keeps repeat runs isolated: the old database is deleted before
// each start, and a killed run cannot leave a database that changes the next one.
const dbDir = join(tmpdir(), "yiyayo-e2e-12001");
rmSync(dbDir, { recursive: true, force: true });
mkdirSync(dbDir, { recursive: true });
const dbPath = join(dbDir, "e2e.db");

const env = {
  ...process.env,
  YIYAYO_DB: dbPath,
  YIYAYO_EXPOSE_TOKENS: "1",
  YIYAYO_SEED_ADMIN: "1",
  PYTHONUNBUFFERED: "1",
};

// Keep the suite deterministic: never let a developer's real voice/LLM
// credentials turn on server-side providers during the run.
for (const name of [
  "DATABASE_URL",
  "GROQ_API_KEY",
  "VOICE_ASR_URL",
  "VOICE_ASR_KEY",
  "VOICE_ASR_MODEL",
  "VOICE_TTS_URL",
  "VOICE_TTS_KEY",
  "VOICE_TTS_MODEL",
  "VOICE_TTS_VOICE",
  "LLM_BASE_URL",
  "LLM_API_KEY",
  "LLM_MODEL",
]) {
  delete env[name];
}

const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
const child = spawn(
  python,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "12001", "--log-level", "warning"],
  { cwd: apiDir, env, stdio: "inherit" }
);

let stopping = false;

function cleanup() {
  try {
    rmSync(dbDir, { recursive: true, force: true });
  } catch {
    // best effort; the temp directory is disposable
  }
}

function shutdown(signal) {
  if (stopping) return;
  stopping = true;
  if (!child.killed) child.kill(signal);
  cleanup();
  process.exit(0);
}

process.on("SIGINT", () => shutdown("SIGINT"));
process.on("SIGTERM", () => shutdown("SIGTERM"));
process.on("exit", cleanup);

child.on("exit", (code, signal) => {
  if (stopping) return;
  cleanup();
  process.exit(code ?? (signal ? 1 : 0));
});
