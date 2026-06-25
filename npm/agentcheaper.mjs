#!/usr/bin/env node
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const exe = process.platform === "win32" ? "agentcheaper.exe" : "agentcheaper";
const releaseBin = join(root, "target", "release", exe);
const debugBin = join(root, "target", "debug", exe);
const args = process.argv.slice(2);

function run(command, commandArgs, options = {}) {
  return spawnSync(command, commandArgs, {
    stdio: "inherit",
    cwd: root,
    shell: process.platform === "win32",
    ...options
  });
}

if (existsSync(releaseBin)) {
  const result = run(releaseBin, args);
  process.exit(result.status ?? 1);
}

if (existsSync(debugBin)) {
  const result = run(debugBin, args);
  process.exit(result.status ?? 1);
}

const cargoCheck = spawnSync("cargo", ["--version"], {
  stdio: "ignore",
  shell: process.platform === "win32"
});

if (cargoCheck.status !== 0) {
  console.error("agentcheaper needs Rust/Cargo for GitHub npm installs.");
  console.error("Install Rust from https://rustup.rs, then rerun: npx github:Harzva/make-agents-cheaper --help");
  process.exit(1);
}

const result = run("cargo", ["run", "--quiet", "--manifest-path", join(root, "Cargo.toml"), "--", ...args]);
process.exit(result.status ?? 1);
