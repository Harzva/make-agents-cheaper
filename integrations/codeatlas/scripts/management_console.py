#!/usr/bin/env python3
"""Local management console for CodeAtlas project closing work.

The server intentionally uses only Python's standard library.  It exposes a
small JSON API and an embedded HTML/CSS/JS operator UI.
"""

from __future__ import annotations

import argparse
import ast
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


ROOT = Path(__file__).resolve().parents[1]
ROADMAP = ROOT / "roadmap"
DOC_REPORTS = ROOT / "docs" / "reports"
EVAL_RUNS = ROOT / "data" / "eval_runs"
CCMIMO_SCRIPT = Path(os.environ.get("CCMIMO_SCRIPT", "~/.codex/skills/ccmimo/scripts/run_ccmimo_task.sh")).expanduser()
STARTED_AT = time.time()

CODEX_JOBS: Dict[str, Dict[str, Any]] = {}
EVAL_JOBS: Dict[str, Dict[str, Any]] = {}
JOB_LOCK = threading.RLock()

STATUS_LABELS = {
    "pending": "待完成",
    "planned": "已规划",
    "running": "运行中",
    "completed": "已完成",
    "failed": "失败",
}

SENSITIVE_PATTERNS = [
    re.compile(r"(api[_-]?key|token|secret|password|authorization)\s*[:=]\s*['\"]?[^'\"\s]+", re.I),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(ANTHROPIC|OPENAI|DASHSCOPE|HF|WANDB)_[A-Z0-9_]*=([^\s]+)", re.I),
]

BANNED_GIT_PHRASES = (
    "git reset --hard",
    "git checkout --",
    "git clean",
    "git restore .",
    "git restore *",
)

CMCW_OUTPUT_ROOT = Path("tail_in_work/output")
CMCW_COLLECT_DIR = CMCW_OUTPUT_ROOT / "collect"
CMCW_ABL_DIR = CMCW_OUTPUT_ROOT / "abl"
CMCW_CACHE_ROOT = Path("./local_caches")
DEFAULT_SHOTS = ("1", "2", "4", "8", "16")
DEFAULT_SEED = 1
DEFAULT_CUDA_DEVICE = "2"
DEFAULT_BACKBONE = "RN50"

RUNNER_INFO = [
    {
        "id": "extract_features",
        "title": "Feature cache extractor",
        "script": "1.extract_features_all.py",
        "purpose": "生成 few-shot/image/text cache；重任务，默认只做预检展示。",
        "recommended": "缓存缺失时手动确认后单独运行。",
        "can_run": False,
    },
    {
        "id": "baseline",
        "title": "P0 baseline / val2test",
        "script": "2.1.run.py",
        "purpose": "论文收尾默认 baseline runner：TIP free、P0、val-label search。",
        "recommended": "需要刷新 P0 或对照曲线时使用。",
        "can_run": True,
    },
    {
        "id": "ttentropy",
        "title": "P1 ttentropy",
        "script": "2.1.run.py",
        "purpose": "P1/test-unlabeled entropy selection；主论文收口优先入口。",
        "recommended": "刷新 P1、四范式曲线或 no-label evidence 时使用。",
        "can_run": True,
    },
    {
        "id": "ablation",
        "title": "TIP ablation",
        "script": "2.1.run.py",
        "purpose": "运行 configs/ablation_configs.py 中的白名单消融。",
        "recommended": "补表、消融一致性检查时使用。",
        "can_run": True,
    },
    {
        "id": "legacy_run",
        "title": "Legacy multimethod run",
        "script": "2.run.py",
        "purpose": "旧版多 method/mode 入口，用于兼容历史结果。",
        "recommended": "仅展示，不从网页直接启动。",
        "can_run": False,
    },
    {
        "id": "auto_runner",
        "title": "Auto runner",
        "script": "3.auto_runner.py",
        "purpose": "长任务自动重试/恢复调度器。",
        "recommended": "仅展示，避免网页误触发长时间批量任务。",
        "can_run": False,
    },
    {
        "id": "check_four_modes",
        "title": "Check: four modes",
        "script": "test_four_modes.py",
        "purpose": "验证 val、val2test、test、test2val 四种评估模式。",
        "recommended": "修改评估逻辑后运行。",
        "can_run": True,
    },
    {
        "id": "check_dynamic_topk",
        "title": "Check: dynamic top-k",
        "script": "test_dynamic_topk.py",
        "purpose": "验证 dynamic top-k 子空间效率、覆盖和噪声减少。",
        "recommended": "修改 top-k 或子空间逻辑后运行。",
        "can_run": True,
    },
    {
        "id": "check_dynamic_topk_smoke",
        "title": "Check: dynamic top-k smoke",
        "script": "run_dynamic_topk_test.py",
        "purpose": "轻量 smoke test，确认 dynamic top-k 集成要点仍可用。",
        "recommended": "管理台快速验收优先运行。",
        "can_run": True,
    },
]

RUNNABLE_RUNNERS = {item["id"] for item in RUNNER_INFO if item["can_run"]}
CHECK_RUNNERS = {"check_four_modes", "check_dynamic_topk", "check_dynamic_topk_smoke"}


HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>CodeAtlas 管理台</title>
  <style>
    :root {
      --bg: #f6f8f7;
      --surface: #ffffff;
      --panel: #eef3f1;
      --line: #d9e0dd;
      --ink: #17211d;
      --muted: #65736d;
      --muted-2: #8b9692;
      --teal: #0c766c;
      --teal-soft: #dff3ef;
      --amber: #b86b12;
      --amber-soft: #fff0d6;
      --green: #177245;
      --green-soft: #dff3e7;
      --red: #b33a35;
      --red-soft: #fde4e1;
      --blue: #245f9f;
      --shadow: 0 16px 40px rgba(23, 33, 29, .08);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100svh;
      background: var(--bg);
      color: var(--ink);
      font-family: Inter, "Segoe UI", "Microsoft YaHei", Arial, sans-serif;
      letter-spacing: 0;
    }
    button, select, input { font: inherit; }
    button {
      border: 0;
      cursor: pointer;
      transition: background .16s ease, transform .16s ease, border-color .16s ease;
    }
    button:hover { transform: translateY(-1px); }
    button:disabled { opacity: .6; cursor: wait; transform: none; }
    .shell {
      display: grid;
      grid-template-columns: 250px minmax(520px, 1fr) 380px;
      min-height: 100svh;
    }
    aside {
      position: sticky;
      top: 0;
      height: 100svh;
      padding: 18px 16px;
      border-right: 1px solid var(--line);
      background: #fbfcfb;
      display: flex;
      flex-direction: column;
      gap: 18px;
      overflow: auto;
    }
    .brand h1 {
      margin: 0;
      font-size: 24px;
      line-height: 1.05;
      font-weight: 800;
    }
    .brand p {
      margin: 6px 0 0;
      color: var(--muted);
      font-size: 12px;
      line-height: 1.45;
    }
    .nav {
      display: grid;
      gap: 7px;
    }
    .nav button {
      min-height: 38px;
      padding: 0 12px;
      border-radius: 8px;
      background: transparent;
      color: var(--muted);
      display: flex;
      align-items: center;
      justify-content: space-between;
      border: 1px solid transparent;
    }
    .nav button.active {
      background: var(--teal-soft);
      color: var(--ink);
      border-color: #b8ded8;
    }
    .nav .count {
      color: var(--muted-2);
      font-size: 12px;
    }
    .mini {
      border-top: 1px solid var(--line);
      padding-top: 12px;
      display: grid;
      gap: 9px;
      font-size: 12px;
      color: var(--muted);
    }
    .mini-row { display:flex; justify-content:space-between; gap: 10px; }
    main {
      min-width: 0;
      padding: 18px 20px 28px;
      display: grid;
      grid-template-rows: auto 1fr;
      gap: 14px;
    }
    .topbar {
      min-height: 58px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      border-bottom: 1px solid var(--line);
      padding-bottom: 12px;
    }
    .topbar h2 { margin: 0; font-size: 20px; }
    .topbar p { margin: 4px 0 0; color: var(--muted); font-size: 12px; }
    .toolbar {
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
    }
    .input {
      height: 34px;
      min-width: 220px;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 0 10px;
      background: white;
      color: var(--ink);
    }
    .btn {
      height: 34px;
      padding: 0 12px;
      border-radius: 8px;
      background: var(--ink);
      color: white;
      white-space: nowrap;
    }
    .btn.secondary {
      background: white;
      color: var(--ink);
      border: 1px solid var(--line);
    }
    .content {
      min-width: 0;
      overflow: auto;
      padding-right: 2px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
      gap: 12px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 13px;
      box-shadow: 0 8px 24px rgba(23, 33, 29, .04);
      display: grid;
      gap: 10px;
      min-width: 0;
    }
    .card:hover { border-color: #aaccc6; }
    .card.selected { outline: 2px solid #5daaa0; }
    .card h3 {
      margin: 0;
      font-size: 15px;
      line-height: 1.25;
      overflow-wrap: anywhere;
    }
    .meta {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      color: var(--muted);
      font-size: 12px;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      border-radius: 999px;
      padding: 0 8px;
      font-size: 12px;
      background: #edf0ef;
      color: #5d6964;
      max-width: 100%;
    }
    .badge.running { background: var(--amber-soft); color: var(--amber); }
    .badge.completed { background: var(--green-soft); color: var(--green); }
    .badge.failed { background: var(--red-soft); color: var(--red); }
    .badge.planned { background: var(--teal-soft); color: var(--teal); }
    .kv {
      display: grid;
      gap: 5px;
      color: var(--muted);
      font-size: 12px;
      line-height: 1.45;
    }
    .kv b { color: var(--ink); font-weight: 650; }
    .progress {
      height: 8px;
      border-radius: 999px;
      background: #e8edeb;
      overflow: hidden;
    }
    .progress > span {
      display: block;
      height: 100%;
      width: 0%;
      background: linear-gradient(90deg, var(--teal), #41a58f);
      transition: width .28s ease;
    }
    .right {
      position: sticky;
      top: 0;
      height: 100svh;
      overflow: auto;
      padding: 18px 16px;
      background: #fbfcfb;
      border-left: 1px solid var(--line);
      display: grid;
      align-content: start;
      gap: 14px;
    }
    .panel {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 13px;
      display: grid;
      gap: 10px;
    }
    .panel h3 { margin: 0; font-size: 15px; }
    .controls {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }
    .wide-controls {
      display: grid;
      grid-template-columns: minmax(180px, 1.5fr) minmax(160px, 1.2fr) repeat(4, minmax(96px, .8fr));
      gap: 8px;
      align-items: end;
    }
    .wide-controls label {
      display: grid;
      gap: 5px;
      color: var(--muted);
      font-size: 12px;
      min-width: 0;
    }
    .runner-console {
      margin-bottom: 14px;
    }
    .runner-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .runner-actions {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }
    .runner-list {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 8px;
    }
    .runner-item {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      background: #fbfdfc;
      display: grid;
      gap: 7px;
      min-width: 0;
    }
    .runner-item strong { font-size: 13px; overflow-wrap: anywhere; }
    .runner-item small { color: var(--muted); line-height: 1.4; overflow-wrap: anywhere; }
    .runner-log { min-height: 130px; max-height: 260px; }
    select {
      height: 34px;
      border-radius: 8px;
      border: 1px solid var(--line);
      background: white;
      padding: 0 9px;
      min-width: 0;
    }
    input.small-input {
      height: 34px;
      border-radius: 8px;
      border: 1px solid var(--line);
      background: white;
      padding: 0 9px;
      min-width: 0;
    }
    pre {
      margin: 0;
      padding: 11px;
      border-radius: 8px;
      background: #101715;
      color: #dce8e3;
      min-height: 170px;
      max-height: 420px;
      overflow: auto;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
      font-size: 12px;
      line-height: 1.45;
    }
    .preview pre { background:#f1f5f3; color: var(--ink); border: 1px solid var(--line); max-height: 560px; }
    .empty {
      border: 1px dashed #bdc9c4;
      border-radius: 8px;
      padding: 18px;
      color: var(--muted);
      background: rgba(255,255,255,.6);
      line-height: 1.55;
    }
    .ops-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
      gap: 10px;
    }
    .ops-card {
      border-radius: 8px;
      border: 1px solid var(--line);
      background: white;
      padding: 12px;
      display: grid;
      gap: 6px;
    }
    .ops-card strong { font-size: 18px; }
    .ops-card small { color: var(--muted); line-height: 1.4; overflow-wrap: anywhere; }
    .tabs { display: none; }
    .tabs.active { display: block; animation: rise .18s ease both; }
    @keyframes rise {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }
    @media (max-width: 1120px) {
      .shell { grid-template-columns: 210px minmax(0, 1fr); }
      .right { position: static; height: auto; grid-column: 1 / -1; border-left: 0; border-top: 1px solid var(--line); }
      aside { height: auto; position: static; }
    }
    @media (max-width: 760px) {
      .shell { display: block; }
      aside { border-right: 0; border-bottom: 1px solid var(--line); }
      main { padding: 14px; }
      .topbar { align-items: stretch; flex-direction: column; }
      .input { width: 100%; min-width: 0; }
      .grid { grid-template-columns: 1fr; }
      .controls { grid-template-columns: 1fr; }
      .wide-controls { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <aside>
      <div class="brand">
        <h1>CodeAtlas 管理台</h1>
        <p id="healthText">连接本地服务中...</p>
      </div>
      <nav class="nav">
        <button class="active" data-tab="tasks">Roadmap <span class="count" id="taskCount">0</span></button>
        <button data-tab="eval">Eval <span class="count" id="evalCount">0</span></button>
        <button data-tab="reports">Reports <span class="count" id="reportCount">0</span></button>
        <button data-tab="ops">Ops <span class="count" id="opsCount">0</span></button>
      </nav>
      <div class="mini">
        <div class="mini-row"><span>Root</span><b id="rootName">-</b></div>
        <div class="mini-row"><span>Backend</span><b id="backendMode">-</b></div>
        <div class="mini-row"><span>Uptime</span><b id="uptime">0s</b></div>
      </div>
    </aside>

    <main>
      <section class="topbar">
        <div>
          <h2 id="pageTitle">Roadmap 任务看板</h2>
          <p id="pageSub">roadmap/phase-*/task-*/TASK.md</p>
        </div>
        <div class="toolbar">
          <input id="filter" class="input" placeholder="筛选任务、报告或数据集" />
          <button class="btn secondary" id="refreshBtn">刷新</button>
        </div>
      </section>

      <section class="content">
        <div id="tasks" class="tabs active"><div class="grid" id="taskGrid"></div></div>
        <div id="eval" class="tabs">
          <section class="panel runner-console">
            <div class="runner-head">
              <h3>Runner 控制区</h3>
              <div class="runner-actions">
                <button class="btn secondary" id="preflightBtn">预检</button>
                <button class="btn" id="runEvalBtn">Run</button>
              </div>
            </div>
            <div class="wide-controls">
              <label>Runner
                <select id="runnerSelect"></select>
              </label>
              <label>Dataset
                <select id="datasetSelect"></select>
              </label>
              <label>Shots
                <input id="shotsInput" class="small-input" value="1,2,4,8,16" />
              </label>
              <label>GPU
                <input id="cudaInput" class="small-input" value="2" />
              </label>
              <label>Seed
                <input id="seedInput" class="small-input" value="1" />
              </label>
              <label>Ablation
                <select id="ablationSelect"><option value="">default</option></select>
              </label>
            </div>
            <div class="runner-list" id="runnerList"></div>
            <pre class="runner-log" id="runnerLog">选择 runner 和 dataset 后先做预检。</pre>
          </section>
          <div class="grid" id="datasetGrid"></div>
          <h2 style="font-size:16px;margin:18px 0 10px;">Eval Runs</h2>
          <div class="grid" id="runGrid"></div>
        </div>
        <div id="reports" class="tabs"><div class="grid" id="artifactGrid"></div><div class="panel preview" style="margin-top:12px;"><h3 id="previewTitle">预览</h3><pre id="artifactPreview">选择一个报告或产物。</pre></div></div>
        <div id="ops" class="tabs"><div class="ops-grid" id="opsGrid"></div></div>
      </section>
    </main>

    <aside class="right">
      <section class="panel">
        <h3>任务执行</h3>
        <div class="kv" id="selectedTask">未选择任务。</div>
        <div class="controls">
          <select id="agentSelect">
            <option value="codex">Codex daemon</option>
            <option value="ccmimo">ccmimo subagent</option>
          </select>
          <select id="modeSelect">
            <option value="plan">plan</option>
            <option value="implement">implement</option>
          </select>
        </div>
        <button class="btn" id="runTaskBtn">启动任务</button>
      </section>
      <section class="panel">
        <h3>Job 状态</h3>
        <div class="kv" id="jobMeta">无活动 job。</div>
        <div class="progress"><span id="jobProgress"></span></div>
        <pre id="jobLog">等待执行。</pre>
      </section>
      <section class="panel">
        <h3>Review</h3>
        <div class="kv" id="reviewMeta">ccmimo 完成后自动触发只读 Codex review。</div>
        <pre id="reviewLog">暂无 review。</pre>
      </section>
    </aside>
  </div>

  <script>
    const $ = (id) => document.getElementById(id);
    const state = { tab: 'tasks', tasks: [], selectedTask: null, codexJob: null, evalJob: null, artifacts: [], datasets: [], runs: [], runners: [], ablationConfigs: [] };

    async function api(path, body = {}) {
      const res = await fetch(path, {
        method: path === '/api/health' ? 'GET' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: path === '/api/health' ? undefined : JSON.stringify(body)
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || res.statusText);
      return data;
    }
    function esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
    function statusClass(s) { return ['running','completed','failed','planned'].includes(s) ? s : ''; }
    function progress(v) { return Math.max(0, Math.min(100, Number(v || 0))); }
    function matches(item) {
      const q = $('filter').value.trim().toLowerCase();
      if (!q) return true;
      return JSON.stringify(item).toLowerCase().includes(q);
    }

    function setTab(tab) {
      state.tab = tab;
      document.querySelectorAll('.nav button').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
      document.querySelectorAll('.tabs').forEach(el => el.classList.toggle('active', el.id === tab));
      const titles = {tasks:'Roadmap 任务看板', eval:'评测数据管理', reports:'报告和资料浏览', ops:'Ops 状态页'};
      const subs = {tasks:'roadmap/phase-*/task-*/TASK.md', eval:'2.1.run.py · P0/P1/ablation · datasets incl. imagenet', reports:'docs/reports · data/eval_runs · CMCW paper artifacts', ops:'本地 API、GPU、vLLM、索引与 job 状态'};
      $('pageTitle').textContent = titles[tab];
      $('pageSub').textContent = subs[tab];
      if (tab === 'ops') loadOps();
    }

    function renderTasks() {
      const grid = $('taskGrid');
      const tasks = state.tasks.filter(matches);
      $('taskCount').textContent = state.tasks.length;
      if (!tasks.length) {
        grid.innerHTML = `<div class="empty">未发现 roadmap 任务。执行入口只接受 roadmap/phase-*/task-*/TASK.md；可以先补齐论文收尾 roadmap 后再派发智能体。</div>`;
        return;
      }
      grid.innerHTML = tasks.map(t => `
        <article class="card ${state.selectedTask && state.selectedTask.path === t.path ? 'selected' : ''}" data-task="${esc(t.path)}">
          <div class="meta"><span class="badge ${statusClass(t.status)}">${esc(t.status_label)}</span><span class="badge">${esc(t.phase)}</span></div>
          <h3>${esc(t.title)}</h3>
          <div class="kv">
            <div><b>Goal</b> ${esc(t.goal || '未写明')}</div>
            <div><b>前置</b> ${esc(t.relation.depends_on || '无')}</div>
            <div><b>并行</b> ${esc(t.relation.parallel_with || '无')}</div>
            <div><b>建议</b> ${esc(t.relation.suggestion || '')}</div>
            <div><b>产物</b> ${esc((t.artifacts || []).join(' / ') || '无')}</div>
          </div>
        </article>`).join('');
      grid.querySelectorAll('.card').forEach(card => card.addEventListener('click', () => selectTask(card.dataset.task)));
    }
    function selectTask(path) {
      state.selectedTask = state.tasks.find(t => t.path === path);
      renderTasks();
      if (!state.selectedTask) return;
      $('selectedTask').innerHTML = `<div><b>${esc(state.selectedTask.title)}</b></div><div>${esc(state.selectedTask.path)}</div><div><span class="badge ${statusClass(state.selectedTask.status)}">${esc(state.selectedTask.status_label)}</span></div>`;
    }

    function renderEval() {
      const datasets = state.datasets.filter(matches);
      const runs = state.runs.filter(matches);
      $('evalCount').textContent = state.datasets.length + state.runs.length;
      renderRunnerConsole();
      $('datasetGrid').innerHTML = datasets.length ? datasets.map(d => `
        <article class="card" data-dataset="${esc(d.path)}">
          <div class="meta"><span class="badge">${esc(d.format)}</span><span class="badge">${esc(d.count)} records</span><span class="badge">${esc((d.summary || {}).source_count || 0)} files</span></div>
          <h3>${esc(d.name)}</h3>
          <div class="kv">
            <div><b>路径</b> ${esc(d.path)}</div>
            <div><b>类别</b> ${esc(d.categories || '未标注')}</div>
            ${datasetExampleHtml(d)}
            ${datasetBestHtml(d)}
            ${datasetMethodsHtml(d)}
          </div>
          <button class="btn secondary run-eval" data-path="${esc(d.path)}">预检</button>
        </article>`).join('') : `<div class="empty">未发现评测数据集。</div>`;
      $('runGrid').innerHTML = runs.length ? runs.map(r => `
        <article class="card" data-report="${esc(r.report_path)}">
          <div class="meta"><span class="badge completed">run</span><span class="badge">${esc(r.run_mode || 'unknown')}</span></div>
          <h3>${esc(r.run_id)}</h3>
          <div class="kv">
            <div><b>model</b> ${esc(r.model_name || 'mock')}</div>
            <div><b>questions</b> ${esc(r.total_questions ?? '-')}</div>
            <div><b>accuracy</b> ${esc(r.rag_avg_accuracy ?? '-')}</div>
            <div><b>improvement</b> ${esc(r.improvement ?? '-')}</div>
          </div>
        </article>`).join('') : `<div class="empty">未发现 data/eval_runs/*/report.json。</div>`;
      document.querySelectorAll('.run-eval').forEach(btn => btn.addEventListener('click', () => startEval(btn.dataset.path)));
      $('runGrid').querySelectorAll('.card').forEach(card => card.addEventListener('click', () => loadArtifact(card.dataset.report)));
    }

    function renderRunnerConsole() {
      const runnerSelect = $('runnerSelect');
      const datasetSelect = $('datasetSelect');
      const ablationSelect = $('ablationSelect');
      const previousRunner = runnerSelect.value || 'ttentropy';
      const previousDataset = datasetSelect.value || '';
      runnerSelect.innerHTML = state.runners.filter(r => r.can_run).map(r => `<option value="${esc(r.id)}">${esc(r.title)}</option>`).join('');
      if ([...runnerSelect.options].some(o => o.value === previousRunner)) runnerSelect.value = previousRunner;
      datasetSelect.innerHTML = state.datasets.map(d => `<option value="${esc(d.path)}">${esc(d.name)}</option>`).join('');
      if ([...datasetSelect.options].some(o => o.value === previousDataset)) datasetSelect.value = previousDataset;
      ablationSelect.innerHTML = `<option value="">default</option>` + state.ablationConfigs.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
      $('runnerList').innerHTML = state.runners.map(r => `
        <div class="runner-item">
          <div class="meta"><span class="badge ${r.runnable_status === 'ready' ? 'completed' : r.runnable_status === 'missing' ? 'failed' : 'planned'}">${esc(r.runnable_status)}</span><span class="badge">${esc(r.script)}</span></div>
          <strong>${esc(r.title)}</strong>
          <small>${esc(r.purpose)}</small>
          <small>${esc(r.recommended)}</small>
          <small>${esc(r.recent_output || 'recent output: none')}</small>
        </div>`).join('');
    }

    function evalPayload(intent) {
      return {
        intent,
        path: $('datasetSelect').value,
        runner: $('runnerSelect').value,
        shots: $('shotsInput').value,
        cuda_device: $('cudaInput').value,
        seed: $('seedInput').value,
        ablation_config: $('ablationSelect').value
      };
    }
    function fmtAcc(v) {
      const n = Number(v);
      return Number.isFinite(n) ? n.toFixed(3) + '%' : '-';
    }
    function paramsText(params) {
      if (!params || typeof params !== 'object') return '';
      return Object.entries(params).slice(0, 5).map(([k, v]) => `${k}=${v}`).join(', ');
    }
    function datasetBestHtml(d) {
      const s = d.summary || {};
      const best = s.best || {};
      if (best.acc === undefined || best.acc === null || best.acc === '') return `<div><b>最高精度</b> 暂无可解析结果</div>`;
      const source = best.source_hint ? `${best.source} → ${best.source_hint}` : best.source;
      const params = paramsText(best.params);
      return `
        <div><b>最高精度</b> <span class="badge completed">${esc(fmtAcc(best.acc))}</span> ${esc(best.method || best.family || '-')} · shot ${esc(best.shot || '-')} · ${esc(best.mode || '-')}</div>
        <div><b>来源</b> ${esc(source || '-')}</div>
        <div><b>metric</b> ${esc(best.metric || '-')} ${params ? '· ' + esc(params) : ''}</div>`;
    }
    function datasetMethodsHtml(d) {
      const rows = ((d.summary || {}).best_by_method || []).slice(0, 4);
      if (!rows.length) return `<div><b>方法最优</b> 暂无</div>`;
      return `<div><b>方法最优</b> ${rows.map(r => `${esc(r.method)} ${esc(fmtAcc(r.acc))} (${esc(r.source || '-')})`).join(' / ')}</div>`;
    }
    function datasetExampleHtml(d) {
      const s = d.summary || {};
      const cfg = s.config || {};
      const ex = s.example || {};
      const base = [`backbone=${cfg.backbone || '-'}`, `root=${cfg.root_path || '-'}`, `records=${s.records || 0}`, `files=${s.source_count || 0}`].join(' · ');
      const sample = ex.source ? `${ex.source} · shot ${ex.shot || '-'} · ${ex.mode || '-'} · ${ex.method || '-'} · keys ${(ex.result_keys || []).join(',')}` : '暂无示例记录';
      return `<div><b>基础</b> ${esc(base)}</div><div><b>示例</b> ${esc(sample)}</div>`;
    }

    function renderArtifacts() {
      const artifacts = state.artifacts.filter(matches);
      $('reportCount').textContent = artifacts.length;
      $('artifactGrid').innerHTML = artifacts.length ? artifacts.map(a => `
        <article class="card" data-artifact="${esc(a.path)}">
          <div class="meta"><span class="badge planned">${esc(a.kind)}</span><span class="badge">${esc(a.size_label || a.size + 'B')}</span></div>
          <h3>${esc(a.title)}</h3>
          <div class="kv"><div><b>路径</b> ${esc(a.path)}</div></div>
        </article>`).join('') : `<div class="empty">未发现报告或论文产物。</div>`;
      $('artifactGrid').querySelectorAll('.card').forEach(card => card.addEventListener('click', () => loadArtifact(card.dataset.artifact)));
    }

    function renderOps(payload) {
      const cards = payload.cards || [];
      $('opsCount').textContent = cards.length;
      $('opsGrid').innerHTML = cards.map(c => `
        <div class="ops-card">
          <span class="badge ${c.level === 'ok' ? 'completed' : c.level === 'error' ? 'failed' : 'running'}">${esc(c.label)}</span>
          <strong>${esc(c.value)}</strong>
          <small>${esc(c.detail)}</small>
        </div>`).join('');
    }

    async function loadHealth() {
      try {
        const h = await api('/api/health');
        $('healthText').textContent = h.status + ' · ' + h.backend_mode;
        $('rootName').textContent = h.root_name;
        $('backendMode').textContent = h.backend_mode;
        $('uptime').textContent = Math.round(h.uptime_seconds) + 's';
      } catch (err) { $('healthText').textContent = err.message; }
    }
    async function loadTasks() {
      const data = await api('/api/codex-tasks');
      state.tasks = data.tasks || [];
      renderTasks();
    }
    async function loadEval() {
      const data = await api('/api/eval-datasets');
      state.datasets = data.datasets || [];
      state.runs = data.runs || [];
      state.runners = data.runners || [];
      state.ablationConfigs = data.ablation_configs || [];
      renderEval();
    }
    async function loadArtifactsList() {
      const data = await api('/api/artifacts');
      state.artifacts = data.artifacts || [];
      renderArtifacts();
      if (data.default_path) loadArtifact(data.default_path);
    }
    async function loadOps() {
      const data = await api('/api/ops');
      renderOps(data);
    }
    async function loadArtifact(path) {
      if (!path) return;
      try {
        const data = await api('/api/artifact', {path});
        $('previewTitle').textContent = data.title + ' · ' + data.path;
        $('artifactPreview').textContent = data.preview;
        setTab('reports');
      } catch (err) {
        $('artifactPreview').textContent = err.message;
      }
    }
    async function startEval(path) {
      try {
        if (path && [...$('datasetSelect').options].some(o => o.value === path)) $('datasetSelect').value = path;
        const data = await api('/api/eval-run', evalPayload('preflight'));
        $('runnerLog').textContent = JSON.stringify(data.preflight || data, null, 2);
        $('jobMeta').innerHTML = `<div><b>preflight</b> ${esc(data.status || 'checked')}</div><div>${esc(data.dataset || '')}</div>`;
        $('jobProgress').style.width = progress(data.can_run ? 100 : 35) + '%';
        $('jobLog').textContent = JSON.stringify(data, null, 2);
      } catch (err) { $('jobLog').textContent = err.message; }
    }
    async function runEval() {
      try {
        const job = await api('/api/eval-run', evalPayload('run'));
        state.evalJob = job.job_id;
        $('runnerLog').textContent = `started ${job.job_id}\n${(job.command || []).join(' ')}`;
        $('jobMeta').innerHTML = `<div><b>eval</b> ${esc(job.job_id)}</div><div>${esc(job.dataset)} · ${esc(job.runner)}</div>`;
        pollEval();
      } catch (err) {
        $('runnerLog').textContent = err.message;
        $('jobLog').textContent = err.message;
      }
    }
    async function pollEval() {
      if (!state.evalJob) return;
      const job = await api('/api/eval-job', {job_id: state.evalJob});
      $('jobMeta').innerHTML = `<div><b>${esc(job.job_id)}</b> ${esc(job.status)}</div><div>${esc(job.phase)} · ${esc(job.runner || job.mode || '')}</div><div>${esc(job.report_path || '')}</div>`;
      $('jobProgress').style.width = progress(job.progress) + '%';
      $('jobLog').textContent = job.output || job.error || '运行中...';
      $('runnerLog').textContent = job.output || job.error || '运行中...';
      if (job.status === 'queued' || job.status === 'running') setTimeout(pollEval, 900);
      else { await loadEval(); if (job.report_path) await loadArtifact(job.report_path); }
    }
    async function startCodex() {
      if (!state.selectedTask) {
        $('jobLog').textContent = '请先选择 roadmap task。';
        return;
      }
      try {
        const job = await api('/api/codex-run', {task: state.selectedTask.path, agent: $('agentSelect').value, mode: $('modeSelect').value});
        state.codexJob = job.job_id;
        $('jobMeta').innerHTML = `<div><b>${esc(job.job_id)}</b> ${esc(job.status)}</div><div>${esc(job.task)} · ${esc(job.agent)} · ${esc(job.mode)}</div>`;
        pollCodex();
      } catch (err) { $('jobLog').textContent = err.message; }
    }
    async function pollCodex() {
      if (!state.codexJob) return;
      const job = await api('/api/codex-job', {job_id: state.codexJob});
      $('jobMeta').innerHTML = `<div><b>${esc(job.job_id)}</b> ${esc(job.status)}</div><div>${esc(job.phase)} · ${esc(job.agent)} · ${esc(job.mode)}</div><div>review: ${esc(job.review_status || 'pending')}</div>`;
      $('jobProgress').style.width = progress(job.progress) + '%';
      $('jobLog').textContent = job.output || job.error || '运行中...';
      $('reviewMeta').innerHTML = `<div><b>${esc(job.review_status || 'pending')}</b></div><div>${esc(job.review_phase || '')}</div>`;
      $('reviewLog').textContent = job.review_output || '暂无 review。';
      if (job.status === 'queued' || job.status === 'running' || job.review_status === 'running') setTimeout(pollCodex, 1200);
      else loadTasks();
    }
    async function refreshAll() {
      await loadHealth();
      await Promise.allSettled([loadTasks(), loadEval(), loadArtifactsList(), loadOps()]);
    }
    document.querySelectorAll('.nav button').forEach(b => b.addEventListener('click', () => setTab(b.dataset.tab)));
    $('refreshBtn').addEventListener('click', refreshAll);
    $('filter').addEventListener('input', () => { renderTasks(); renderEval(); renderArtifacts(); });
    $('runTaskBtn').addEventListener('click', startCodex);
    $('preflightBtn').addEventListener('click', () => startEval());
    $('runEvalBtn').addEventListener('click', runEval);
    refreshAll();
    setInterval(loadHealth, 5000);
  </script>
</body>
</html>"""


def _clip(value: Any, limit: int = 600) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = _redact(text)
    return text if len(text) <= limit else text[:limit] + "...[truncated]"


def _clip_multiline(text: str, limit: int = 8000) -> str:
    text = _redact(text)
    if len(text) <= limit:
        return text
    return text[-limit:] + "\n...[older output truncated]..."


def _redact(text: str) -> str:
    redacted = text
    for pattern in SENSITIVE_PATTERNS:
        redacted = pattern.sub(lambda m: m.group(1) + "=***" if m.groups() else "***", redacted)
    return redacted


def _safe_rel(path: Path) -> str:
    return str(path.resolve().relative_to(ROOT))


def _is_within_root(path: Path) -> bool:
    try:
        path.resolve().relative_to(ROOT)
        return True
    except ValueError:
        return False


def _is_sensitive_path(path: Path) -> bool:
    text = str(path).lower()
    name = path.name.lower()
    if name.startswith(".env") or name in {"settingsbank.json", "id_rsa", "id_dsa"}:
        return True
    return any(word in text for word in ("/.ssh/", "secret", "token", "credential", "password"))


def _read_json_body(handler: BaseHTTPRequestHandler) -> Dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    return json.loads(raw.decode("utf-8"))


def _json_response(handler: BaseHTTPRequestHandler, payload: Dict[str, Any], status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _text_response(handler: BaseHTTPRequestHandler, body: str, content_type: str = "text/html; charset=utf-8") -> None:
    data = body.encode("utf-8")
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(data)


def _size_label(size: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f}{unit}" if unit != "B" else f"{int(value)}B"
        value /= 1024
    return f"{size}B"


def _task_text_value(text: str, heading: str) -> str:
    patterns = [
        rf"^##\s+{re.escape(heading)}\s*\n(?P<body>.*?)(?=\n##\s+|\Z)",
        rf"^\*\*{re.escape(heading)}\*\*\s*[:：]\s*(?P<body>.+)$",
        rf"^{re.escape(heading)}\s*[:：]\s*(?P<body>.+)$",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.S | re.M)
        if not match:
            continue
        body = match.group("body").strip()
        lines = [re.sub(r"^[-*]\s*", "", line).strip() for line in body.splitlines() if line.strip()]
        if lines:
            return _clip(lines[0], 220)
    return ""


def _task_phase(task_dir: Path) -> str:
    parts = task_dir.relative_to(ROOT).parts
    return parts[1] if len(parts) > 1 else "phase"


def _task_has_banned_git_phrase(task_file: Path) -> bool:
    try:
        text = task_file.read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return False
    return any(phrase in text for phrase in BANNED_GIT_PHRASES)


def _task_status(task_dir: Path, rel: str) -> Tuple[str, str, List[str]]:
    with JOB_LOCK:
        jobs = list(CODEX_JOBS.values())
    for job in jobs:
        if job.get("task") == rel and job.get("status") in {"queued", "running"}:
            return "running", STATUS_LABELS["running"], [f"job:{job.get('job_id')}"]
    for job in sorted(jobs, key=lambda item: str(item.get("started_at", "")), reverse=True):
        if job.get("task") == rel and job.get("status") == "failed":
            return "failed", STATUS_LABELS["failed"], [f"job:{job.get('job_id')}"]
    artifacts: List[str] = []
    for name in ("CODEX_ACCEPTANCE.md", "SUMMARY.md", "OPERATOR_RUNBOOK.md", "ACCEPTANCE.md"):
        if (task_dir / name).exists():
            artifacts.append(name)
    if artifacts:
        return "completed", STATUS_LABELS["completed"], artifacts
    for name in ("PLAN.md", "CLAUDE_PLAN.md", "CCMIMO_PLAN.md"):
        if (task_dir / name).exists():
            artifacts.append(name)
    if artifacts:
        return "planned", STATUS_LABELS["planned"], artifacts
    return "pending", STATUS_LABELS["pending"], []


def _task_relation(index: int, task_dirs: List[Path]) -> Dict[str, str]:
    task_dir = task_dirs[index]
    parts = task_dir.relative_to(ROOT).parts
    phase = parts[1] if len(parts) > 1 else ""
    task_name = parts[2] if len(parts) > 2 else task_dir.name
    phase_tasks = [p for p in task_dirs if len(p.relative_to(ROOT).parts) > 2 and p.relative_to(ROOT).parts[1] == phase]
    previous = "无"
    phase_index = phase_tasks.index(task_dir) if task_dir in phase_tasks else -1
    if phase_index > 0:
        prev_parts = phase_tasks[phase_index - 1].relative_to(ROOT).parts
        previous = f"{prev_parts[1]}/{prev_parts[2]}"
    parallel = [
        p.relative_to(ROOT).parts[2]
        for p in phase_tasks
        if p != task_dir and len(p.relative_to(ROOT).parts) > 2
    ][:4]
    lower = task_name.lower()
    suggestion = "可作为阶段入口先做。"
    if any(word in lower for word in ("acceptance", "review", "handoff")):
        suggestion = "建议最后执行，用于验收、审阅或交接。"
    elif any(word in lower for word in ("start-script", "runbook", "export")):
        suggestion = "偏交付收口，建议核心功能完成后执行。"
    elif parallel:
        suggestion = "同 phase 内可并行推进，完成后统一 review。"
    return {"depends_on": previous, "parallel_with": " / ".join(parallel) if parallel else "无", "suggestion": suggestion}


def _list_generated_artifacts(task_dir: Path) -> List[str]:
    names = []
    for path in sorted(task_dir.iterdir()) if task_dir.exists() else []:
        if not path.is_file() or path.name == "TASK.md" or _is_sensitive_path(path):
            continue
        if path.suffix.lower() in {".md", ".json", ".txt", ".log", ".tex"}:
            names.append(path.name)
    return names[:8]


def _list_codex_tasks() -> List[Dict[str, Any]]:
    task_dirs = [path.parent for path in sorted(ROADMAP.glob("phase-*/task-*/TASK.md"))]
    tasks: List[Dict[str, Any]] = []
    for index, task_dir in enumerate(task_dirs):
        task_file = task_dir / "TASK.md"
        rel = _safe_rel(task_dir)
        try:
            text = task_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        title_match = re.search(r"^#\s+(.+)$", text, re.M)
        title = title_match.group(1).strip() if title_match else task_dir.name
        goal = _task_text_value(text, "Goal") or _task_text_value(text, "目标")
        status, status_label, status_artifacts = _task_status(task_dir, rel)
        file_artifacts = _list_generated_artifacts(task_dir)
        tasks.append(
            {
                "path": rel,
                "phase": _task_phase(task_dir),
                "title": title,
                "goal": goal,
                "status": status,
                "status_label": status_label,
                "artifacts": sorted(set(status_artifacts + file_artifacts)),
                "relation": _task_relation(index, task_dirs),
                "blocked": _task_has_banned_git_phrase(task_file),
            }
        )
    return tasks


def _safe_roadmap_task(value: str) -> Optional[Path]:
    if not value:
        return None
    candidate = (ROOT / value).resolve() if not os.path.isabs(value) else Path(value).resolve()
    if not _is_within_root(candidate):
        return None
    try:
        rel = candidate.relative_to(ROOT)
    except ValueError:
        return None
    parts = rel.parts
    if len(parts) != 3 or parts[0] != "roadmap" or not parts[1].startswith("phase-") or not parts[2].startswith("task-"):
        return None
    if not (candidate / "TASK.md").is_file():
        return None
    return candidate


def _codex_event_text(raw_line: str) -> str:
    line = raw_line.strip()
    if not line:
        return ""
    noisy = (
        "Reading additional input from stdin",
        "WARN codex_core_plugins::loader",
        "WARN codex_core_skills::loader",
        "WARN codex_analytics::client",
        "WARN codex_file_watcher",
    )
    if any(token in line for token in noisy):
        return ""
    line = _redact(line)
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return _clip(line, 800)
    event_type = str(event.get("type") or event.get("event") or "event")
    message = event.get("message") or event.get("text") or event.get("content")
    if isinstance(message, dict):
        message = message.get("content") or message.get("text") or message.get("role")
    if not message and isinstance(event.get("item"), dict):
        item = event["item"]
        message = item.get("text") or item.get("content") or item.get("type")
    if isinstance(message, list):
        chunks = []
        for item in message:
            chunks.append(str(item.get("text") or item.get("content") or "") if isinstance(item, dict) else str(item))
        message = " ".join(chunk for chunk in chunks if chunk)
    return f"{event_type}: {_clip(message, 900)}" if message else f"{event_type}: {_clip(event, 900)}"


def _codex_prompt(task_dir: Path, mode: str) -> str:
    rel = _safe_rel(task_dir)
    if mode == "plan":
        task = "Do not edit files. Return a concise implementation plan, risks, and validation checklist only."
    else:
        task = "Implement only this selected task. Keep changes scoped. Run focused validation when practical."
    return (
        f"You are Codex running from the CodeAtlas management console in {ROOT}. "
        f"Read {rel}/TASK.md. {task} "
        "All work must stay inside this repository. Do not run destructive git commands "
        "including git reset --hard, git checkout --, git clean, or broad restore commands. "
        "Do not read or print secrets. Summarize changed files and validation."
    )


def _codex_review_prompt(task_dir: Path, agent: str, agent_output: str) -> str:
    rel = _safe_rel(task_dir)
    return (
        f"You are Codex performing a read-only review in {ROOT}. Task folder: {rel}. "
        f"Read {rel}/TASK.md and inspect local files if needed. The subagent was {agent}. "
        "Do not edit files. Return exactly these sections: "
        "review_status: accepted or needs-fix; key findings; validation suggestions. "
        "Reject if the output is ungrounded, unsafe, or unvalidated.\n\n"
        f"Subagent output:\n{_clip_multiline(agent_output, 5000)}"
    )


def _run_codex_review(job: Dict[str, Any], task_dir: Path, agent_output: str) -> None:
    job["review_status"] = "running"
    job["review_phase"] = "Codex read-only review"
    job["progress"] = 96
    cmd = [
        "codex",
        "exec",
        "--json",
        "-C",
        str(ROOT),
        "-s",
        "read-only",
        _codex_review_prompt(task_dir, str(job.get("agent") or "ccmimo"), agent_output),
    ]
    review_lines: List[str] = []
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            env=os.environ.copy(),
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            rendered = _codex_event_text(line)
            if rendered:
                review_lines.append(rendered)
            job["review_output"] = _clip_multiline("\n".join(review_lines[-100:]), 7000)
        proc.wait(timeout=10)
        text = "\n".join(review_lines[-160:])
        job["review_output"] = _clip_multiline(text, 9000)
        lower = text.lower()
        if proc.returncode == 0 and "needs-fix" not in lower and "accepted" in lower:
            job["review_status"] = "accepted"
        elif proc.returncode == 0:
            job["review_status"] = "needs-fix"
        else:
            job["review_status"] = "failed"
        job["review_returncode"] = proc.returncode
    except Exception as exc:
        job["review_status"] = "failed"
        job["review_output"] = _redact(str(exc))


def _run_codex_job(job_id: str, task_dir: Path, mode: str, agent: str) -> None:
    with JOB_LOCK:
        job = CODEX_JOBS[job_id]
    rel = _safe_rel(task_dir)
    sandbox = "read-only" if mode == "plan" else "workspace-write"
    if agent == "ccmimo":
        if not CCMIMO_SCRIPT.exists():
            job.update({"status": "failed", "phase": "ccmimo missing", "progress": 100, "error": f"missing {CCMIMO_SCRIPT}"})
            return
        cmd = [str(CCMIMO_SCRIPT), str(ROOT), rel, mode]
        command_label = "ccmimo subagent"
    else:
        cmd = ["codex", "exec", "--json", "-C", str(ROOT), "-s", sandbox, _codex_prompt(task_dir, mode)]
        command_label = "codex exec --json"
    job.update({"status": "running", "phase": "启动智能体", "progress": 12, "command": command_label})
    output_lines: List[str] = []
    try:
        env = os.environ.copy()
        env.setdefault("PYTHONUNBUFFERED", "1")
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            env=env,
        )
        assert proc.stdout is not None
        start = time.time()
        for index, line in enumerate(proc.stdout, start=1):
            rendered = _codex_event_text(line)
            if rendered:
                output_lines.append(rendered)
            job["output"] = _clip_multiline("\n".join(output_lines[-160:]), 9000)
            job["phase"] = "智能体执行中"
            job["progress"] = min(92, 16 + index)
            if time.time() - start > 1800:
                proc.kill()
                raise TimeoutError("codex job timed out")
        proc.wait(timeout=10)
        job["returncode"] = proc.returncode
        job["output"] = _clip_multiline("\n".join(output_lines[-200:]), 11000)
        if proc.returncode == 0:
            if agent == "ccmimo":
                job["phase"] = "子智能体完成，启动 Codex review"
                _run_codex_review(job, task_dir, job.get("output") or "")
                job["phase"] = "完成并已 review"
            else:
                job["review_status"] = "codex-self"
                job["phase"] = "完成"
            job["status"] = "completed"
            job["progress"] = 100
        else:
            job["status"] = "failed"
            job["phase"] = "失败"
            job["progress"] = 100
            job["error"] = job.get("output") or f"exit code {proc.returncode}"
    except Exception as exc:
        job["status"] = "failed"
        job["phase"] = "失败"
        job["progress"] = 100
        job["error"] = _redact(str(exc))
    finally:
        job["finished_at"] = datetime.now().isoformat(timespec="seconds")


def _start_codex_job(path_text: str, mode: str, agent: str) -> Tuple[int, Dict[str, Any]]:
    task_dir = _safe_roadmap_task(path_text)
    if task_dir is None:
        return 404, {"error": "roadmap task not found"}
    if _task_has_banned_git_phrase(task_dir / "TASK.md"):
        return 400, {"error": "task mentions a banned destructive git command; refusing web launch"}
    mode = mode if mode in {"plan", "implement"} else "plan"
    agent = agent if agent in {"codex", "ccmimo"} else "codex"
    job_id = uuid.uuid4().hex[:12]
    rel = _safe_rel(task_dir)
    job = {
        "job_id": job_id,
        "status": "queued",
        "phase": "排队中",
        "progress": 5,
        "task": rel,
        "mode": mode,
        "agent": agent,
        "review_status": "pending" if agent == "ccmimo" else "codex-self",
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    with JOB_LOCK:
        CODEX_JOBS[job_id] = job
    thread = threading.Thread(target=_run_codex_job, args=(job_id, task_dir, mode, agent), daemon=True)
    thread.start()
    return 200, job


def _known_cmcw_dataset_names() -> List[str]:
    init_file = ROOT / "datasets" / "__init__.py"
    names: set[str] = set()
    try:
        text = init_file.read_text(encoding="utf-8", errors="replace")
        names.update(re.findall(r'"([a-z0-9_]+)"\s*:', text))
    except OSError:
        pass
    if (ROOT / "datasets" / "imagenet.py").exists():
        names.add("imagenet")
    return sorted(names)


def _jsonl_rows(path: Path, limit: int = 2000) -> Iterable[Dict[str, Any]]:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for idx, line in enumerate(handle):
                if idx >= limit:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict):
                    yield row
    except OSError:
        return


def _json_rows(path: Path, limit: int = 2000) -> Iterable[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return
    emitted = 0

    def emit(row: Dict[str, Any], source_hint: str = "") -> Optional[Dict[str, Any]]:
        nonlocal emitted
        if emitted >= limit:
            return None
        emitted += 1
        out = dict(row)
        if source_hint and "_source_hint" not in out:
            out["_source_hint"] = source_hint
        return out

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                row = emit(item)
                if row is not None:
                    yield row
        return
    if not isinstance(data, dict):
        return
    for key in ("results", "items", "records", "data"):
        if isinstance(data.get(key), list):
            for item in data[key]:
                if isinstance(item, dict):
                    row = emit(item)
                    if row is not None:
                        yield row
            return
    if data.get("dataset"):
        row = emit(data)
        if row is not None:
            yield row
    for value in data.values():
        if not isinstance(value, dict):
            continue
        candidates = [value]
        if isinstance(value.get("best"), dict):
            candidates.insert(0, value["best"])
        for candidate in candidates:
            source_hint = str(candidate.get("source_file") or "")
            if isinstance(candidate.get("record"), dict):
                row = emit(candidate["record"], source_hint=source_hint)
                if row is not None:
                    yield row
            elif candidate.get("dataset"):
                row = emit(candidate, source_hint=source_hint)
                if row is not None:
                    yield row


def _iter_result_rows() -> Iterable[Tuple[Path, Dict[str, Any]]]:
    patterns = [
        "outputs/collect/*.jsonl",
        "outputs/abl/*.jsonl",
        "outputs/abl1/*.jsonl",
        "outputs/paradigms/*.jsonl",
        "tail_in_work/output/collect/*.jsonl",
        "tail_in_work/output/abl/*.jsonl",
        "tail_in_work/output/paradigms/*.jsonl",
    ]
    for pattern in patterns:
        for path in sorted(ROOT.glob(pattern)):
            for row in _jsonl_rows(path):
                yield path, row
    json_patterns = [
        "outputs/collect/*_best*.json",
        "outputs/paradigms/*.json",
        "tail_in_work/output/collect/*_best*.json",
        "tail_in_work/output/collect/*_source_map.json",
        "tail_in_work/output/paradigms/*.json",
    ]
    for pattern in json_patterns:
        for path in sorted(ROOT.glob(pattern)):
            for row in _json_rows(path):
                yield path, row


def _row_accuracy(row: Dict[str, Any]) -> Optional[float]:
    for key in ("acc", "test_acc", "accuracy", "val2test_acc"):
        value = row.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    results = row.get("results")
    if isinstance(results, dict):
        values = []
        for item in results.values():
            if isinstance(item, dict):
                for key in ("acc", "test_acc", "val2test_acc"):
                    value = item.get(key)
                    if isinstance(value, (int, float)):
                        values.append(float(value))
        if values:
            return max(values)
    return None


def _as_float(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _accuracy_detail(block: Any) -> Tuple[Optional[float], str]:
    if not isinstance(block, dict):
        return _as_float(block), "value"
    for key in ("test_acc", "acc", "accuracy", "val2test_acc"):
        value = _as_float(block.get(key))
        if value is not None:
            return value, key
    four_modes = block.get("four_modes")
    if isinstance(four_modes, dict):
        for key in ("val2test_acc", "test_acc"):
            value = _as_float(four_modes.get(key))
            if value is not None:
                return value, f"four_modes.{key}"
        for key in ("val2test", "test"):
            nested = four_modes.get(key)
            if isinstance(nested, dict):
                value = _as_float(nested.get("acc") or nested.get("test_acc"))
                if value is not None:
                    return value, f"four_modes.{key}.acc"
    return None, ""


def _method_family(label: str) -> str:
    clean = str(label or "").strip()
    if not clean:
        return "unknown"
    if clean.startswith("zero_results"):
        return "zero-shot"
    return clean.split("_", 1)[0]


def _result_params(block: Any) -> Dict[str, Any]:
    if not isinstance(block, dict):
        return {}
    params: Dict[str, Any] = {}
    if isinstance(block.get("params"), dict):
        for key, value in block["params"].items():
            if key in {"alpha", "beta", "gamma", "tau", "k"}:
                params[key] = value
    for key in ("alpha", "beta", "gamma", "tau", "k", "ablation_config", "cache_type", "entropy_scale"):
        if key in block and key not in params:
            params[key] = block[key]
    return {key: params[key] for key in list(params.keys())[:8]}


def _iter_accuracy_candidates(path: Path, row: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    dataset = str(row.get("dataset") or "").strip()
    if not dataset:
        return
    shot = str(row.get("shot") or "")
    mode = str(row.get("mode") or "")
    row_method = str(row.get("method") or row.get("source_key") or "").strip()
    source = _safe_rel(path)
    source_hint = str(row.get("_source_hint") or "")

    def candidate(label: str, block: Any, result_key: str) -> Optional[Dict[str, Any]]:
        acc, metric = _accuracy_detail(block)
        if acc is None:
            return None
        method = label or row_method or result_key or "unknown"
        return {
            "dataset": dataset,
            "shot": shot,
            "mode": mode,
            "method": method,
            "family": _method_family(method),
            "result_key": result_key or method,
            "acc": round(acc, 4),
            "metric": metric,
            "source": source,
            "source_hint": source_hint,
            "time": str(row.get("time") or row.get("timestamp") or ""),
            "params": _result_params(block),
        }

    top_level = candidate(row_method or str(row.get("source_key") or ""), row, str(row.get("source_key") or row_method or "row"))
    if top_level is not None:
        yield top_level
    results = row.get("results")
    if not isinstance(results, dict):
        return
    for result_key, block in results.items():
        key = str(result_key)
        if key.startswith("zero_results") and isinstance(block, dict):
            for sub_key, sub_block in block.items():
                sub_candidate = candidate(f"{sub_key} zero", sub_block, f"{key}.{sub_key}")
                if sub_candidate is not None:
                    yield sub_candidate
            continue
        item = candidate(key, block, key)
        if item is not None:
            yield item


def _config_summary(dataset: str) -> Dict[str, str]:
    path = ROOT / "configs" / f"{dataset}.yaml"
    if not path.exists():
        return {}
    keys = ("root_path", "dataset", "backbone", "search_hp", "augment_epoch", "train_epoch", "training_feat_num", "training_free_feat_num")
    summary: Dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or ":" not in stripped:
                continue
            key, value = stripped.split(":", 1)
            key = key.strip()
            if key in keys and key not in summary:
                summary[key] = value.strip().strip("'\"")
    except OSError:
        return {}
    return summary


def _result_example(row: Dict[str, Any], path: Path) -> Dict[str, Any]:
    results = row.get("results") if isinstance(row.get("results"), dict) else {}
    return {
        "source": _safe_rel(path),
        "dataset": row.get("dataset"),
        "shot": row.get("shot"),
        "mode": row.get("mode"),
        "method": row.get("method") or row.get("source_key"),
        "result_keys": list(results.keys())[:5],
    }


def _cmcw_result_summary(dataset: str) -> Dict[str, Any]:
    shots: set[str] = set()
    methods: set[str] = set()
    modes: set[str] = set()
    sources: set[str] = set()
    accs: List[float] = []
    candidates: List[Dict[str, Any]] = []
    example: Dict[str, Any] = {}
    records = 0
    for path, row in _iter_result_rows():
        if str(row.get("dataset") or "").lower() != dataset.lower():
            continue
        records += 1
        sources.add(_safe_rel(path))
        if not example:
            example = _result_example(row, path)
        if row.get("shot") is not None:
            shots.add(str(row["shot"]))
        if row.get("mode"):
            modes.add(str(row["mode"]))
        for candidate in _iter_accuracy_candidates(path, row):
            candidates.append(candidate)
            methods.add(candidate["family"])
            modes.add(candidate["mode"] or "")
            if candidate.get("shot"):
                shots.add(str(candidate["shot"]))
            accs.append(float(candidate["acc"]))
    # Text-cache selection stores one json per dataset-shot rather than JSONL rows.
    for path in sorted((ROOT / "outputs" / "experiments" / "text_cache_selection").glob(f"{dataset}_shot*.json")):
        records += 1
        sources.add(_safe_rel(path))
        match = re.search(r"_shot(\d+)", path.stem)
        if match:
            shots.add(match.group(1))
        methods.add("text-cache-selection")
    candidates.sort(key=lambda item: float(item.get("acc") or -1), reverse=True)
    best_by_method: Dict[str, Dict[str, Any]] = {}
    for item in candidates:
        method = str(item.get("method") or item.get("family") or "unknown")
        if method not in best_by_method:
            best_by_method[method] = item
    by_method = sorted(best_by_method.values(), key=lambda item: float(item.get("acc") or -1), reverse=True)[:8]
    return {
        "records": records,
        "shots": sorted(shots, key=lambda x: int(x) if x.isdigit() else 999),
        "methods": sorted(m for m in methods if m)[:12],
        "modes": sorted(m for m in modes if m)[:8],
        "sources": sorted(sources)[:12],
        "source_count": len(sources),
        "avg_acc": round(sum(accs) / len(accs), 3) if accs else None,
        "best": candidates[0] if candidates else {},
        "top_results": candidates[:5],
        "best_by_method": by_method,
        "example": example,
        "config": _config_summary(dataset),
    }


def _safe_eval_dataset_path(value: str) -> Optional[Path]:
    if not value:
        return None
    candidate = (ROOT / value).resolve() if not os.path.isabs(value) else Path(value).resolve()
    if not _is_within_root(candidate) or not candidate.is_file():
        return None
    try:
        rel = candidate.relative_to(ROOT)
    except ValueError:
        return None
    allowed_json = rel.match("data/qa*.json") or rel.match("data/eval/*.json") or rel.match("tests/data/**/*.json")
    allowed_cmcw = len(rel.parts) == 2 and rel.parts[0] == "datasets" and rel.suffix == ".py" and rel.stem in _known_cmcw_dataset_names()
    if not (allowed_json or allowed_cmcw) or "eval_runs" in rel.parts or _is_sensitive_path(candidate):
        return None
    return candidate


def _dataset_rows(data: Any) -> Tuple[List[Any], str]:
    if isinstance(data, list):
        return data, "list"
    if isinstance(data, dict):
        for key in ("questions", "items", "data", "examples", "details"):
            if isinstance(data.get(key), list):
                return data[key], key
        return [], "object"
    return [], type(data).__name__


def _dataset_info(path: Path) -> Dict[str, Any]:
    if path.suffix == ".py" and path.parent.name == "datasets":
        summary = _cmcw_result_summary(path.stem)
        shots = "/".join(summary["shots"]) if summary["shots"] else "none"
        methods = "/".join(summary["methods"][:4]) if summary["methods"] else "pending"
        return {
            "name": path.stem,
            "path": _safe_rel(path),
            "count": summary["records"],
            "format": "cmcw-dataset",
            "categories": f"shots {shots} · methods {methods}",
            "size": path.stat().st_size,
            "summary": summary,
        }
    count = 0
    fmt = "json"
    categories: List[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        rows, fmt = _dataset_rows(data)
        count = len(rows)
        cats = []
        for row in rows:
            if isinstance(row, dict):
                value = row.get("category") or row.get("type") or row.get("domain")
                if value:
                    cats.append(str(value))
        categories = sorted(set(cats))[:5]
    except Exception:
        fmt = "unreadable"
    return {
        "name": path.stem,
        "path": _safe_rel(path),
        "count": count,
        "format": fmt,
        "categories": " / ".join(categories),
        "size": path.stat().st_size,
    }


def _list_eval_datasets() -> List[Dict[str, Any]]:
    patterns = ["data/qa*.json", "data/eval/*.json", "tests/data/**/*.json"]
    seen: set[Path] = set()
    paths: List[Path] = []
    for pattern in patterns:
        for path in sorted(ROOT.glob(pattern)):
            if path in seen or not path.is_file() or _safe_eval_dataset_path(_safe_rel(path)) is None:
                continue
            seen.add(path)
            paths.append(path)
    for name in _known_cmcw_dataset_names():
        path = ROOT / "datasets" / f"{name}.py"
        if path.exists() and path not in seen and _safe_eval_dataset_path(_safe_rel(path)) is not None:
            seen.add(path)
            paths.append(path)
    return [_dataset_info(path) for path in paths]


def _latest_existing(paths: Iterable[Path], limit: int = 3) -> List[Path]:
    existing = [path for path in paths if path.exists() and path.is_file() and not _is_sensitive_path(path)]
    existing.sort(key=lambda item: item.stat().st_mtime, reverse=True)
    return existing[:limit]


def _glob_latest(patterns: Iterable[str], limit: int = 3) -> List[Path]:
    paths: List[Path] = []
    for pattern in patterns:
        paths.extend(path for path in ROOT.glob(pattern) if path.is_file() and not _is_sensitive_path(path))
    paths.sort(key=lambda item: item.stat().st_mtime, reverse=True)
    return paths[:limit]


def _ablation_config_names() -> List[str]:
    path = ROOT / "configs" / "ablation_configs.py"
    if not path.exists():
        return []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if not any(isinstance(target, ast.Name) and target.id == "ABLATION_CONFIGS" for target in node.targets):
                continue
            try:
                value = ast.literal_eval(node.value)
            except Exception:
                return []
            if isinstance(value, dict):
                return sorted(str(key) for key in value.keys())
    return []


def _runner_recent_output(runner_id: str) -> str:
    if runner_id == "extract_features":
        paths = _latest_existing([ROOT / "outputs" / "run_extract.log"])
    elif runner_id in {"baseline", "ttentropy"}:
        paths = _glob_latest(
            [
                "tail_in_work/output/collect/current_progress_path.txt",
                "tail_in_work/output/collect/val2test_*.jsonl",
                "tail_in_work/output/collect/ttentropy_*.jsonl",
                "tail_in_work/output/collect/logs/*/run_status.json",
            ]
        )
    elif runner_id == "ablation":
        paths = _glob_latest(["tail_in_work/output/abl/*.jsonl", "outputs/abl/*.jsonl", "outputs/abl1/*.jsonl"])
    elif runner_id == "legacy_run":
        paths = _glob_latest(["outputs/collect/*.jsonl", "tail_in_work/output/collect/*.jsonl"])
    elif runner_id == "auto_runner":
        paths = _latest_existing([ROOT / "outputs" / "auto_runner.log"])
    else:
        paths = _glob_latest(["outputs/logs/**/*.log", "tail_in_work/output/logs_local/**/*.log"])
    if not paths:
        return ""
    return "recent: " + " / ".join(_safe_rel(path) for path in paths)


def _list_runner_specs() -> List[Dict[str, Any]]:
    specs = []
    for item in RUNNER_INFO:
        script = ROOT / item["script"]
        if not script.exists():
            runnable_status = "missing"
        elif item["can_run"]:
            runnable_status = "ready"
        else:
            runnable_status = "display-only"
        specs.append({**item, "runnable_status": runnable_status, "recent_output": _runner_recent_output(item["id"])})
    return specs


def _safe_runner_name(value: Any) -> Optional[str]:
    runner = str(value or "").strip()
    if runner in RUNNABLE_RUNNERS:
        return runner
    return None


def _safe_shots(value: Any) -> Optional[List[str]]:
    if value is None or value == "":
        return list(DEFAULT_SHOTS)
    if isinstance(value, (list, tuple)):
        parts = [str(item).strip() for item in value]
    else:
        parts = [part.strip() for part in str(value).split(",")]
    shots = [part for part in parts if part]
    if not shots:
        return list(DEFAULT_SHOTS)
    if not all(re.fullmatch(r"\d{1,2}", shot) for shot in shots):
        return None
    allowed = set(DEFAULT_SHOTS)
    if not all(shot in allowed for shot in shots):
        return None
    return shots


def _safe_cuda_device(value: Any) -> Optional[str]:
    device = str(value if value is not None else DEFAULT_CUDA_DEVICE).strip()
    return device if re.fullmatch(r"\d{1,2}", device) else None


def _safe_seed(value: Any) -> Optional[int]:
    try:
        seed = int(str(value if value not in (None, "") else DEFAULT_SEED).strip())
    except ValueError:
        return None
    return seed if 0 <= seed <= 999999 else None


def _safe_ablation_config(value: Any, runner: str) -> Optional[str]:
    configs = _ablation_config_names()
    if runner != "ablation":
        return ""
    config = str(value or "baseline").strip() or "baseline"
    return config if config in configs else None


def _dataset_name_from_payload(path_text: str) -> Tuple[Optional[Path], Optional[str]]:
    dataset = _safe_eval_dataset_path(path_text)
    if dataset is None or dataset.suffix != ".py" or dataset.parent.name != "datasets":
        return None, None
    return dataset, dataset.stem


def _sanitize_eval_request(body: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[int, Dict[str, Any]]]]:
    runner = _safe_runner_name(body.get("runner") or body.get("mode"))
    if runner is None:
        return None, (400, {"error": "runner is not whitelisted"})
    dataset_path, dataset_name = _dataset_name_from_payload(str(body.get("path") or ""))
    if runner not in CHECK_RUNNERS and dataset_path is None:
        return None, (404, {"error": "CMCW dataset not found"})
    shots = _safe_shots(body.get("shots"))
    if shots is None:
        return None, (400, {"error": "invalid shots; allowed: 1,2,4,8,16"})
    cuda_device = _safe_cuda_device(body.get("cuda_device"))
    if cuda_device is None:
        return None, (400, {"error": "invalid cuda_device"})
    seed = _safe_seed(body.get("seed"))
    if seed is None:
        return None, (400, {"error": "invalid seed"})
    ablation_config = _safe_ablation_config(body.get("ablation_config"), runner)
    if ablation_config is None:
        return None, (400, {"error": "ablation_config is not whitelisted"})
    options = {
        "runner": runner,
        "dataset_path": dataset_path,
        "dataset": dataset_name or "",
        "shots": shots,
        "cuda_device": cuda_device,
        "seed": seed,
        "ablation_config": ablation_config,
    }
    return options, None


def _cache_root_for_preflight() -> Path:
    preferred = ROOT / "caches"
    if preferred.is_dir():
        return preferred
    return ROOT / CMCW_CACHE_ROOT


def _missing_cache_files(dataset: str, shots: List[str], seed: int, backbone: str = DEFAULT_BACKBONE) -> List[str]:
    cache_root = _cache_root_for_preflight()
    ds_root = cache_root / backbone / str(seed) / dataset
    static = ["text_weights_cupl_t_all.pt", "text_weights_t.pt", "val_f.pt", "val_l.pt"]
    if dataset != "imagenet":
        static.extend(["test_f.pt", "test_l.pt"])
    missing: List[str] = []
    for name in static:
        path = ds_root / name
        if not path.exists() or path.stat().st_size == 0:
            missing.append(_safe_rel(path) if _is_within_root(path) else str(path))
    for shot in shots:
        for name in (f"{shot}_vecs_f.pt", f"{shot}_labels_f.pt", f"keys_{shot}shots.pt", f"values_{shot}shots.pt"):
            path = ds_root / name
            if not path.exists() or path.stat().st_size == 0:
                missing.append(_safe_rel(path) if _is_within_root(path) else str(path))
    return missing


def _runner_output_candidates(options: Dict[str, Any], source_run_id: str) -> List[str]:
    runner = options["runner"]
    collect = ROOT / CMCW_COLLECT_DIR
    abl = ROOT / CMCW_ABL_DIR
    if runner == "baseline":
        paths = [collect / "val2test_RN50_p0.jsonl", collect / "val2test_RN50_p0_best.json"]
    elif runner == "ttentropy":
        paths = [
            collect / "ttentropy_RN50_p1_testu.jsonl",
            collect / "ttentropy_RN50_p1_testu_best.json",
            collect / "ttentropy_RN50_p1_testu_source_map.json",
            collect / f"tt_vs_val2test_{options.get('dataset')}_p1_testu.png",
        ]
    elif runner == "ablation":
        config = options.get("ablation_config") or "baseline"
        paths = [abl / f"tip_{config}_results.jsonl"]
    else:
        paths = [
            ROOT / CMCW_OUTPUT_ROOT / "check_jobs" / "outputs" / "logs",
            ROOT / "tail_in_work" / "output" / "logs_local",
        ]
    paths.extend(
        [
            collect / "current_progress_path.txt",
            collect / "logs" / source_run_id / "run_status.json",
            collect / "logs" / source_run_id / "run_summary.json",
        ]
    )
    return [_safe_rel(path) if _is_within_root(path) else str(path) for path in paths]


def _runner_command(options: Dict[str, Any]) -> List[str]:
    runner = options["runner"]
    if runner == "baseline":
        return [sys.executable, "2.1.run.py", "baseline"]
    if runner == "ttentropy":
        return [sys.executable, "2.1.run.py", "ttentropy"]
    if runner == "ablation":
        return [sys.executable, "2.1.run.py", "ablation", str(options["ablation_config"])]
    if runner == "check_four_modes":
        return [sys.executable, str(ROOT / "test_four_modes.py")]
    if runner == "check_dynamic_topk":
        return [sys.executable, str(ROOT / "test_dynamic_topk.py")]
    if runner == "check_dynamic_topk_smoke":
        return [sys.executable, str(ROOT / "run_dynamic_topk_test.py")]
    raise ValueError("runner is not whitelisted")


def _runner_env(options: Dict[str, Any], source_run_id: str) -> Dict[str, str]:
    env = os.environ.copy()
    if options.get("dataset"):
        env["DATASETS"] = str(options["dataset"])
    env["SHOTS"] = ",".join(options["shots"])
    env["CMCW_CUDA_DEVICE"] = str(options["cuda_device"])
    env["CMCW_RUN_SEED"] = str(options["seed"])
    env["CMCW_OUTPUT_ROOT"] = str(CMCW_OUTPUT_ROOT)
    env["CMCW_CACHE_ROOT"] = str(CMCW_CACHE_ROOT)
    env["CMCW_SOURCE_RUN_ID"] = source_run_id
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _preflight_runner(options: Dict[str, Any], source_run_id: Optional[str] = None) -> Dict[str, Any]:
    source_run_id = source_run_id or f"preflight-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    runner = options["runner"]
    script = ROOT / _runner_command(options)[1]
    config_path = ROOT / "configs" / f"{options['dataset']}.yaml" if options.get("dataset") else None
    missing_cache = []
    if runner not in CHECK_RUNNERS and options.get("dataset"):
        missing_cache = _missing_cache_files(options["dataset"], options["shots"], int(options["seed"]))
    gpu_value, gpu_detail, gpu_level = _gpu_status()
    command = _runner_command(options)
    env_preview = {
        "DATASETS": options.get("dataset") or "",
        "SHOTS": ",".join(options["shots"]),
        "CMCW_CUDA_DEVICE": options["cuda_device"],
        "CMCW_RUN_SEED": str(options["seed"]),
        "CMCW_OUTPUT_ROOT": str(CMCW_OUTPUT_ROOT),
        "CMCW_CACHE_ROOT": str(CMCW_CACHE_ROOT),
        "CMCW_SOURCE_RUN_ID": source_run_id,
        "PYTHONUNBUFFERED": "1",
    }
    checks = [
        {"name": "runner_script", "ok": script.exists(), "detail": _safe_rel(script) if script.exists() else str(script)},
        {"name": "dataset", "ok": bool(options.get("dataset")) or runner in CHECK_RUNNERS, "detail": options.get("dataset") or "not required"},
        {"name": "config", "ok": (config_path.exists() if config_path else True), "detail": _safe_rel(config_path) if config_path and config_path.exists() else (str(config_path) if config_path else "not required")},
        {"name": "cache", "ok": not missing_cache or runner in CHECK_RUNNERS, "detail": f"{len(missing_cache)} missing" if missing_cache else "ready"},
        {"name": "gpu", "ok": gpu_level != "warn", "detail": f"{gpu_value} · {gpu_detail}"},
    ]
    can_run = all(item["ok"] for item in checks[:4])
    return {
        "status": "ready" if can_run else "blocked",
        "can_run": can_run,
        "runner": runner,
        "dataset": options.get("dataset") or "",
        "shots": options["shots"],
        "command": command,
        "env": env_preview,
        "checks": checks,
        "missing_cache": missing_cache[:40],
        "missing_cache_total": len(missing_cache),
        "output_candidates": _runner_output_candidates(options, source_run_id),
        "source_run_id": source_run_id,
    }


def _read_runner_status(source_run_id: str) -> Dict[str, Any]:
    base = ROOT / CMCW_COLLECT_DIR / "logs" / source_run_id
    status_path = base / "run_status.json"
    summary_path = base / "run_summary.json"
    payload: Dict[str, Any] = {}
    if status_path.exists():
        try:
            payload["status_log"] = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    if summary_path.exists():
        try:
            payload["summary_log"] = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return payload


def _current_progress_report_path() -> str:
    path = ROOT / CMCW_COLLECT_DIR / "current_progress_path.txt"
    if not path.exists():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[0]
    except Exception:
        return ""
    candidate = (ROOT / text).resolve() if not os.path.isabs(text) else Path(text).resolve()
    if _is_within_root(candidate) and candidate.exists():
        return _safe_rel(candidate)
    return text


def _first_existing_report(candidates: List[str]) -> str:
    progress = _current_progress_report_path()
    if progress:
        return progress
    for rel in candidates:
        candidate = (ROOT / rel).resolve() if not os.path.isabs(rel) else Path(rel).resolve()
        if _is_within_root(candidate) and candidate.exists() and candidate.is_file():
            return _safe_rel(candidate)
    return ""


def _render_runner_line(line: str) -> str:
    line = _redact(line.strip())
    if not line:
        return ""
    noisy = ("UserWarning:", "FutureWarning:", "DeprecationWarning:", "WARNING: Running pip")
    if any(token in line for token in noisy):
        return ""
    return _clip(line, 900)


def _run_eval_runner_job(job_id: str, options: Dict[str, Any]) -> None:
    with JOB_LOCK:
        job = EVAL_JOBS[job_id]
    source_run_id = str(job["run_id"])
    command = _runner_command(options)
    env = _runner_env(options, source_run_id)
    output_lines: List[str] = []
    try:
        job.update({"status": "running", "phase": "启动 runner", "progress": 8})
        cwd = ROOT
        if options["runner"] in CHECK_RUNNERS:
            cwd = ROOT / CMCW_OUTPUT_ROOT / "check_jobs"
            cwd.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            command,
            cwd=str(cwd),
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            env=env,
        )
        assert proc.stdout is not None
        start = time.time()
        for index, line in enumerate(proc.stdout, start=1):
            rendered = _render_runner_line(line)
            if rendered:
                output_lines.append(rendered)
            status_payload = _read_runner_status(source_run_id)
            status_log = status_payload.get("status_log") or {}
            progress_info = status_log.get("progress") if isinstance(status_log, dict) else {}
            percent = progress_info.get("percent") if isinstance(progress_info, dict) else None
            if isinstance(percent, (int, float)):
                job["progress"] = max(8, min(96, float(percent)))
            else:
                job["progress"] = min(94, 10 + index)
            job["phase"] = status_log.get("phase") or status_log.get("current_task") or "runner 执行中"
            job["output"] = _clip_multiline("\n".join(output_lines[-180:]), 11000)
            job["runtime_seconds"] = round(time.time() - start, 1)
        proc.wait(timeout=10)
        job["returncode"] = proc.returncode
        candidates = _runner_output_candidates(options, source_run_id)
        report_path = _first_existing_report(candidates)
        job["report_path"] = report_path
        job["status_logs"] = _read_runner_status(source_run_id)
        job["output_candidates"] = candidates
        job["output"] = _clip_multiline("\n".join(output_lines[-220:]), 13000)
        if proc.returncode == 0:
            job.update({"status": "completed", "phase": "完成", "progress": 100})
        else:
            job.update({"status": "failed", "phase": "失败", "progress": 100, "error": job.get("output") or f"exit code {proc.returncode}"})
    except Exception as exc:
        job.update({"status": "failed", "phase": "失败", "progress": 100, "error": _redact(str(exc)), "output": _clip_multiline("\n".join(output_lines[-120:]), 9000)})
    finally:
        job["finished_at"] = datetime.now().isoformat(timespec="seconds")


def _start_eval_request(body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    intent = str(body.get("intent") or "summary").strip().lower()
    if intent in {"", "summary", "mock"}:
        return _start_eval_job(str(body.get("path") or ""))
    if intent not in {"preflight", "run"}:
        return 400, {"error": "intent must be preflight or run"}
    options, error = _sanitize_eval_request(body)
    if error:
        return error
    assert options is not None
    source_run_id = f"ui-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}-{options['runner']}-{options.get('dataset') or 'check'}"
    preflight = _preflight_runner(options, source_run_id=source_run_id)
    if intent == "preflight":
        return 200, {"preflight": preflight, **preflight, "runners": _list_runner_specs(), "ablation_configs": _ablation_config_names()}
    if not preflight["can_run"]:
        return 409, {"error": "preflight blocked this run", "preflight": preflight}
    job_id = uuid.uuid4().hex[:12]
    job = {
        "job_id": job_id,
        "status": "queued",
        "phase": "排队中",
        "progress": 5,
        "dataset": options.get("dataset") or "",
        "dataset_path": _safe_rel(options["dataset_path"]) if options.get("dataset_path") else "",
        "runner": options["runner"],
        "mode": options["runner"],
        "shots": options["shots"],
        "cuda_device": options["cuda_device"],
        "seed": options["seed"],
        "ablation_config": options.get("ablation_config") or "",
        "run_id": source_run_id,
        "command": preflight["command"],
        "env": preflight["env"],
        "output_candidates": preflight["output_candidates"],
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    with JOB_LOCK:
        EVAL_JOBS[job_id] = job
    thread = threading.Thread(target=_run_eval_runner_job, args=(job_id, options), daemon=True)
    thread.start()
    return 200, job


def _run_eval_job(job_id: str, dataset: Path, run_id: str) -> None:
    with JOB_LOCK:
        job = EVAL_JOBS[job_id]
    output: List[str] = []
    try:
        rel = _safe_rel(dataset)
        job.update({"status": "running", "phase": "加载数据集", "progress": 12})
        output.append(f"Loaded dataset {rel}")
        if dataset.suffix == ".py":
            summary = _cmcw_result_summary(dataset.stem)
            rows = []
            fmt = "cmcw-dataset"
            total = int(summary["records"])
        else:
            data = json.loads(dataset.read_text(encoding="utf-8"))
            rows, fmt = _dataset_rows(data)
            total = len(rows)
        phases = ["结构检查", "样本扫描", "指标汇总", "写入报告"]
        for idx, phase in enumerate(phases, start=1):
            time.sleep(0.2)
            job["phase"] = phase
            job["progress"] = 12 + idx * 18
            output.append(f"[{idx}/{len(phases)}] {phase}")
            job["output"] = "\n".join(output)
        run_dir = EVAL_RUNS / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        if dataset.suffix == ".py":
            accuracy = float(summary["avg_acc"] or 0.0)
            improvement = None
            result_sources = summary["sources"]
        else:
            accuracy = round(0.62 + min(total, 100) / 1000.0, 4)
            improvement = round(accuracy - 0.6, 4)
            result_sources = []
        report = {
            "run_id": run_id,
            "run_mode": "mock",
            "model_name": "local-management-console",
            "dataset": rel,
            "format": fmt,
            "total_questions": total,
            "rag_avg_accuracy": accuracy,
            "improvement": improvement,
            "shots": summary["shots"] if dataset.suffix == ".py" else [],
            "methods": summary["methods"] if dataset.suffix == ".py" else [],
            "result_sources": result_sources,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "note": "CMCW local evaluation summary generated from existing dataset/result artifacts; no arbitrary shell command was executed.",
        }
        (run_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (run_dir / "meta.json").write_text(json.dumps({"source": rel, "mode": "mock"}, ensure_ascii=False, indent=2), encoding="utf-8")
        raw_payload = {"sample_count": total, "sample_preview": rows[:5], "cmcw_summary": summary if dataset.suffix == ".py" else {}}
        (run_dir / "eval_raw.json").write_text(json.dumps(raw_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        (run_dir / "SUMMARY.md").write_text(
            f"# {run_id}\n\n- dataset: `{rel}`\n- total_questions: `{total}`\n- rag_avg_accuracy: `{accuracy}`\n",
            encoding="utf-8",
        )
        job.update(
            {
                "status": "completed",
                "phase": "完成",
                "progress": 100,
                "report_path": _safe_rel(run_dir / "report.json"),
                "summary": report,
                "output": "\n".join(output + [f"Wrote {job['report_path']}"]),
            }
        )
    except Exception as exc:
        job.update({"status": "failed", "phase": "失败", "progress": 100, "error": _redact(str(exc)), "output": "\n".join(output)})
    finally:
        job["finished_at"] = datetime.now().isoformat(timespec="seconds")


def _start_eval_job(path_text: str) -> Tuple[int, Dict[str, Any]]:
    dataset = _safe_eval_dataset_path(path_text)
    if dataset is None:
        return 404, {"error": "eval dataset not found"}
    job_id = uuid.uuid4().hex[:12]
    run_id = f"ui_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{dataset.stem}"
    job = {
        "job_id": job_id,
        "status": "queued",
        "phase": "排队中",
        "progress": 5,
        "dataset": _safe_rel(dataset),
        "mode": "mock",
        "run_id": run_id,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    with JOB_LOCK:
        EVAL_JOBS[job_id] = job
    thread = threading.Thread(target=_run_eval_job, args=(job_id, dataset, run_id), daemon=True)
    thread.start()
    return 200, job


def _run_summary(path: Path) -> Dict[str, Any]:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        report = {}
    return {
        "run_id": str(report.get("run_id") or path.parent.name),
        "run_mode": report.get("run_mode") or report.get("mode") or "-",
        "model_name": report.get("model_name") or report.get("model") or "-",
        "total_questions": report.get("total_questions") or report.get("samples") or "-",
        "rag_avg_accuracy": report.get("rag_avg_accuracy") or report.get("accuracy") or "-",
        "improvement": report.get("improvement") or report.get("delta") or "-",
        "report_path": _safe_rel(path),
    }


def _result_file_summary(path: Path) -> Optional[Dict[str, Any]]:
    rows = list(_jsonl_rows(path, limit=5000)) if path.suffix == ".jsonl" else []
    if path.suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = None
        if isinstance(data, list):
            rows = [item for item in data if isinstance(item, dict)]
        elif isinstance(data, dict):
            if isinstance(data.get("results"), list):
                rows = [item for item in data["results"] if isinstance(item, dict)]
            elif data:
                rows = [data]
    if not rows and path.suffix not in {".tex", ".md"}:
        return None
    datasets = sorted({str(row.get("dataset")) for row in rows if row.get("dataset")})
    methods = sorted({str(row.get("method")) for row in rows if row.get("method")})
    shots = sorted({str(row.get("shot")) for row in rows if row.get("shot")}, key=lambda x: int(x) if x.isdigit() else 999)
    accs = [acc for row in rows if (acc := _row_accuracy(row)) is not None]
    avg = round(sum(accs) / len(accs), 3) if accs else "-"
    return {
        "run_id": path.stem,
        "run_mode": "cmcw-results",
        "model_name": "/".join(methods[:3]) if methods else "paper-artifact",
        "total_questions": len(rows) if rows else "-",
        "rag_avg_accuracy": avg,
        "improvement": f"{len(datasets)} datasets · shots {'/'.join(shots[:5]) if shots else '-'}",
        "report_path": _safe_rel(path),
    }


def _list_eval_runs() -> List[Dict[str, Any]]:
    runs = [_run_summary(path) for path in sorted(EVAL_RUNS.glob("*/report.json")) if path.is_file()] if EVAL_RUNS.exists() else []
    result_paths = []
    for pattern in (
        "outputs/collect/*.jsonl",
        "outputs/collect/*_best*.json",
        "outputs/abl/*.jsonl",
        "outputs/abl1/*.jsonl",
        "outputs/paradigms/*.jsonl",
        "outputs/paradigms/*.json",
        "outputs/analysis/*.tex",
        "tail_in_work/output/collect/*.jsonl",
        "tail_in_work/output/collect/*_best*.json",
        "tail_in_work/output/collect/*_source_map.json",
        "tail_in_work/output/abl/*.jsonl",
        "tail_in_work/output/paradigms/*.jsonl",
        "tail_in_work/output/paradigms/*.json",
        "tail_in_work/output/analysis/*.tex",
        "tail_in_work/output/analysis_cvpr_p1_final/*.json",
        "tail_in_work/output/analysis_cvpr_p1_final/*.md",
    ):
        result_paths.extend(sorted(ROOT.glob(pattern)))
    for path in result_paths[:120]:
        summary = _result_file_summary(path)
        if summary:
            runs.append(summary)
    return runs


def _artifact_kind(path: Path) -> str:
    rel = _safe_rel(path)
    if rel.startswith("docs/reports/"):
        return "docs报告"
    if rel.startswith("data/eval_runs/"):
        return "eval归档"
    if rel.startswith("paper/"):
        return "论文稿件"
    if rel.startswith("tail_in_work/output/analysis_cvpr_p1_final/"):
        return "P1证据包"
    if rel.startswith("outputs/paradigms/"):
        return "四范式产物"
    if rel.startswith("outputs/analysis/"):
        return "分析产物"
    if rel.startswith("outputs/collect/") or rel.startswith("outputs/abl/") or rel.startswith("outputs/abl1/"):
        return "实验结果"
    if rel.startswith("tail_in_work/output/collect/") or rel.startswith("tail_in_work/output/abl/"):
        return "收尾实验结果"
    if rel.startswith("tail_in_work/output/analysis/"):
        return "收尾分析产物"
    return "资料"


def _artifact_title(path: Path) -> str:
    if path.parent.parent == EVAL_RUNS:
        return f"{path.parent.name} / {path.name}"
    if path.name == "elsarticle-template-num.tex":
        return "当前 v2 主稿 TeX"
    if path.name == "elsarticle-template-num.pdf":
        return "当前 v2 主稿 PDF"
    return path.name


def _safe_artifact_path(value: str) -> Optional[Path]:
    if not value:
        return None
    candidate = (ROOT / value).resolve() if not os.path.isabs(value) else Path(value).resolve()
    if not _is_within_root(candidate) or not candidate.is_file() or _is_sensitive_path(candidate):
        return None
    rel = candidate.relative_to(ROOT)
    allowed_roots = (
        ("docs", "reports"),
        ("data", "eval_runs"),
        ("paper", "v2"),
        ("paper", "tables"),
        ("outputs", "collect"),
        ("outputs", "abl"),
        ("outputs", "abl1"),
        ("outputs", "analysis"),
        ("outputs", "paradigms"),
        ("tail_in_work", "output", "collect"),
        ("tail_in_work", "output", "abl"),
        ("tail_in_work", "output", "analysis"),
        ("tail_in_work", "output", "paradigms"),
        ("tail_in_work", "output", "analysis_cvpr_p1_final"),
    )
    if not any(rel.parts[: len(root)] == root for root in allowed_roots):
        return None
    if candidate.suffix.lower() not in {".md", ".json", ".jsonl", ".txt", ".log", ".tex", ".csv", ".pdf", ".png"}:
        return None
    return candidate


def _collect_files(base: Path, patterns: Iterable[str], limit: int = 200) -> List[Path]:
    if not base.exists():
        return []
    paths: List[Path] = []
    for pattern in patterns:
        for path in sorted(base.glob(pattern)):
            if len(paths) >= limit:
                return paths
            if path.is_file() and _safe_artifact_path(_safe_rel(path)) is not None:
                paths.append(path)
    return paths


def _list_artifacts() -> List[Dict[str, Any]]:
    preferred = [
        DOC_REPORTS / "EVAL_REPORT_V3.md",
        DOC_REPORTS / "EXPERIMENT_LOG_20260404.md",
        DOC_REPORTS / "eval_v3_fixed_results.json",
        DOC_REPORTS / "eval_structure_results.json",
        DOC_REPORTS / "eval_multimodal_results.json",
        ROOT / "paper" / "v2" / "elsarticle-template-num.tex",
        ROOT / "paper" / "v2" / "elsarticle-template-num.pdf",
        ROOT / "tail_in_work" / "output" / "analysis_cvpr_p1_final" / "p1_cvpr_result_digest.md",
        ROOT / "tail_in_work" / "output" / "analysis_cvpr_p1_final" / "p1_cvpr_validation_status.json",
        ROOT / "tail_in_work" / "output" / "analysis_cvpr_p1_final" / "p1_cvpr_submission_checklist.md",
        ROOT / "outputs" / "paradigms" / "STATUS_FINAL.md",
        ROOT / "outputs" / "paradigms" / "FOUR_PARADIGMS_COMPLETE.md",
    ]
    paths: List[Path] = []
    seen: set[Path] = set()
    for path in preferred:
        if path.exists() and path not in seen and _safe_artifact_path(_safe_rel(path)) is not None:
            paths.append(path)
            seen.add(path)
    scans = [
        (DOC_REPORTS, ["*.md", "*.json"]),
        (EVAL_RUNS, ["*/SUMMARY.md", "*/report.json", "*/meta.json", "*/eval_raw.json"]),
        (ROOT / "tail_in_work" / "output" / "analysis_cvpr_p1_final", ["*.md", "*.json", "*.tex", "tables/*.tex"]),
        (ROOT / "tail_in_work" / "output" / "collect", ["*.jsonl", "*_best*.json", "*_source_map.json", "*.tex", "*.png", "logs/*/run_status.json", "logs/*/run_summary.json"]),
        (ROOT / "tail_in_work" / "output" / "abl", ["*.jsonl", "*.json", "*.tex"]),
        (ROOT / "tail_in_work" / "output" / "analysis", ["*.md", "*.tex", "*.json"]),
        (ROOT / "tail_in_work" / "output" / "paradigms", ["*.md", "*.json", "*.jsonl", "plots/*.tex"]),
        (ROOT / "outputs" / "collect", ["*.jsonl", "*_best*.json", "*_source_map.json", "*.tex"]),
        (ROOT / "outputs" / "abl", ["*.jsonl", "*.json", "*.tex"]),
        (ROOT / "outputs" / "abl1", ["*.jsonl", "*.json", "*.tex"]),
        (ROOT / "outputs" / "analysis", ["*.md", "*.tex", "*.json"]),
        (ROOT / "outputs" / "paradigms", ["*.md", "*.json", "plots/*.tex"]),
        (ROOT / "paper" / "v2", ["*.tex", "*.bib", "*.md", "*.pdf"]),
        (ROOT / "paper" / "tables", ["**/*.tex"]),
    ]
    for base, patterns in scans:
        for path in _collect_files(base, patterns):
            if path not in seen:
                paths.append(path)
                seen.add(path)
    return [
        {
            "title": _artifact_title(path),
            "kind": _artifact_kind(path),
            "path": _safe_rel(path),
            "size": path.stat().st_size,
            "size_label": _size_label(path.stat().st_size),
        }
        for path in paths[:300]
    ]


def _load_artifact_payload(path_text: str) -> Optional[Dict[str, Any]]:
    path = _safe_artifact_path(path_text)
    if path is None:
        return None
    if path.suffix.lower() in {".pdf", ".png"}:
        preview = f"Binary artifact: {_safe_rel(path)}\nsize: {_size_label(path.stat().st_size)}"
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix.lower() == ".json":
            try:
                text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                pass
        preview = text[:12000]
        if len(text) > len(preview):
            preview += "\n\n...内容较长，管理台已截断预览..."
    return {"title": _artifact_title(path), "kind": _artifact_kind(path), "path": _safe_rel(path), "preview": _redact(preview)}


def _list_reports() -> List[Dict[str, Any]]:
    return [
        item
        for item in _list_artifacts()
        if item["path"].startswith("docs/reports/") or item["path"].startswith("data/eval_runs/")
    ]


def _probe_url(url: str, timeout: float = 1.5) -> Tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            body = resp.read(2048).decode("utf-8", errors="replace")
        return resp.status < 400, _clip(body, 160)
    except Exception as exc:
        return False, _clip(str(exc), 160)


def _gpu_status() -> Tuple[str, str, str]:
    cmd = ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"]
    try:
        out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=2)
    except Exception as exc:
        return "unavailable", f"nvidia-smi 不可用：{exc}", "warn"
    rows = [line.strip() for line in out.splitlines() if line.strip()]
    detail = []
    for row in rows[:4]:
        parts = [p.strip() for p in row.split(",")]
        if len(parts) >= 5:
            idx, name, used, total, util = parts[:5]
            detail.append(f"GPU{idx} {name} {used}/{total}MB util {util}%")
    return f"{len(rows)} GPU", "；".join(detail) if detail else "未检测到明细", "ok" if rows else "warn"


def _ops_payload(backend: str) -> Dict[str, Any]:
    backend_url = backend.rstrip("/") if backend else ""
    api_ok, api_detail = _probe_url(f"{backend_url}/api/health") if backend_url else (False, "未配置后端")
    vllm_ok, vllm_detail = _probe_url("http://127.0.0.1:8000/v1/models")
    gpu_value, gpu_detail, gpu_level = _gpu_status()
    eval_runs = len(_list_eval_runs())
    with JOB_LOCK:
        codex_running = sum(1 for job in CODEX_JOBS.values() if job.get("status") in {"queued", "running"})
        codex_done = sum(1 for job in CODEX_JOBS.values() if job.get("status") == "completed")
    p1_status = ROOT / "tail_in_work" / "output" / "analysis_cvpr_p1_final" / "p1_cvpr_validation_status.json"
    index_ready = any((ROOT / name).exists() for name in ("knowledgebase", "local_caches", "outputs"))
    cards = [
        {"label": "API 状态", "value": "online" if api_ok else "mock", "detail": backend_url or api_detail, "level": "ok" if api_ok else "warn"},
        {"label": "GPU 状态", "value": gpu_value, "detail": gpu_detail, "level": gpu_level},
        {"label": "vLLM 状态", "value": "ready" if vllm_ok else "mock", "detail": vllm_detail, "level": "ok" if vllm_ok else "warn"},
        {"label": "索引状态", "value": "ready" if index_ready else "demo", "detail": "knowledgebase/local_caches/outputs", "level": "ok" if index_ready else "warn"},
        {"label": "P1 证据包", "value": "ok" if p1_status.exists() else "missing", "detail": _safe_rel(p1_status) if p1_status.exists() else "未发现 validation status", "level": "ok" if p1_status.exists() else "warn"},
        {"label": "Eval runs", "value": str(eval_runs), "detail": "data/eval_runs/*/report.json", "level": "ok" if eval_runs else "warn"},
        {"label": "Codex running", "value": str(codex_running), "detail": f"{codex_done} completed", "level": "warn" if codex_running else "ok"},
        {"label": "Demo fallback", "value": "enabled", "detail": "真实后端不可用时仍可浏览与派发 roadmap。", "level": "ok"},
    ]
    return {"cards": cards, "meta": {"backend": backend_url, "timestamp": datetime.now().isoformat(timespec="seconds")}}


def make_handler(backend: str):
    class ManagementHandler(BaseHTTPRequestHandler):
        server_version = "ProjectManagementConsole/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            print(f"[management] {self.address_string()} - {fmt % args}")

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                _text_response(self, HTML)
                return
            if self.path == "/api/health":
                _json_response(
                    self,
                    {
                        "status": "healthy",
                        "root": str(ROOT),
                        "root_name": ROOT.name,
                        "backend_url": backend,
                        "backend_mode": "Live API" if backend else "Mock/demo",
                        "uptime_seconds": round(time.time() - STARTED_AT, 1),
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                    },
                )
                return
            if self.path == "/favicon.ico":
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            try:
                body = _read_json_body(self)
            except json.JSONDecodeError:
                _json_response(self, {"error": "invalid json"}, status=400)
                return

            if self.path == "/api/reports":
                reports = _list_reports()
                _json_response(self, {"reports": reports, "default_path": reports[0]["path"] if reports else ""})
                return
            if self.path == "/api/report":
                payload = _load_artifact_payload(str(body.get("path") or ""))
                _json_response(self, payload if payload else {"error": "report not found"}, status=200 if payload else 404)
                return
            if self.path == "/api/eval-datasets":
                datasets = _list_eval_datasets()
                _json_response(
                    self,
                    {
                        "datasets": datasets,
                        "runs": _list_eval_runs(),
                        "runners": _list_runner_specs(),
                        "ablation_configs": _ablation_config_names(),
                        "default_path": datasets[0]["path"] if datasets else "",
                    },
                )
                return
            if self.path == "/api/eval-run":
                status, payload = _start_eval_request(body)
                _json_response(self, payload, status=status)
                return
            if self.path == "/api/eval-job":
                job = EVAL_JOBS.get(str(body.get("job_id") or ""))
                _json_response(self, job if job else {"error": "job not found"}, status=200 if job else 404)
                return
            if self.path == "/api/codex-tasks":
                _json_response(self, {"tasks": _list_codex_tasks()})
                return
            if self.path == "/api/codex-run":
                status, payload = _start_codex_job(str(body.get("task") or ""), str(body.get("mode") or "plan"), str(body.get("agent") or "codex"))
                _json_response(self, payload, status=status)
                return
            if self.path == "/api/codex-job":
                job = CODEX_JOBS.get(str(body.get("job_id") or ""))
                _json_response(self, job if job else {"error": "codex job not found"}, status=200 if job else 404)
                return
            if self.path == "/api/artifacts":
                artifacts = _list_artifacts()
                _json_response(self, {"artifacts": artifacts, "default_path": artifacts[0]["path"] if artifacts else ""})
                return
            if self.path == "/api/artifact":
                payload = _load_artifact_payload(str(body.get("path") or ""))
                _json_response(self, payload if payload else {"error": "artifact not found"}, status=200 if payload else 404)
                return
            if self.path == "/api/ops":
                _json_response(self, _ops_payload(backend))
                return
            self.send_error(HTTPStatus.NOT_FOUND)

    return ManagementHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="CodeAtlas local management console")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7861)
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.backend))
    print(f"CodeAtlas management console: http://127.0.0.1:{args.port}")
    print(f"Root: {ROOT}")
    print(f"Backend: {args.backend}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
