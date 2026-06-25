import { spawnSync } from "node:child_process";

const cargo = spawnSync("cargo", ["--version"], {
  stdio: "ignore",
  shell: process.platform === "win32"
});

if (cargo.status !== 0) {
  console.warn("agentcheaper: Rust/Cargo not found. The npx wrapper will ask for Rust before running.");
  process.exit(0);
}

const build = spawnSync("cargo", ["build", "--release"], {
  stdio: "inherit",
  shell: process.platform === "win32"
});

if (build.status !== 0) {
  console.warn("agentcheaper: release build did not finish during postinstall; the wrapper can still run via cargo run.");
}
