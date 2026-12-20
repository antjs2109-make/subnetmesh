/* SubnetMesh web console — zero-dependency vanilla JS. */
(function () {
  "use strict";

  const state = {
    meta: null,
    network: null,
    ledger: { length: 0, head_hash: "", verification: null, records: [] },
    result: null,
    activeTab: "run",
  };

  const $ = (sel) => document.querySelector(sel);

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function fmtNum(n, digits) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("en-US", {
      minimumFractionDigits: digits || 0,
      maximumFractionDigits: digits || 0,
    });
  }

  function shortHash(h) {
    if (!h) return "—";
    return h.slice(0, 10) + "…";
  }

  function verdictClass(verdict) {
    return (verdict || "NO_VERIFY").toLowerCase();
  }

  async function api(path, options) {
    const res = await fetch(path, options);
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = body.detail || JSON.stringify(body);
      } catch (err) {
        /* ignore */
      }
      throw new Error(detail);
    }
    return res.json();
  }

  function showError(message) {
    const banner = $("#error-banner");
    if (!message) {
      banner.hidden = true;
      banner.textContent = "";
      return;
    }
    banner.hidden = false;
    banner.textContent = message;
  }

  /* ---------- init ---------- */
  async function init() {
    try {
      const [meta, network, ledger] = await Promise.all([
        api("/api/meta"),
        api("/api/network"),
        api("/api/ledger?limit=100"),
      ]);
      state.meta = meta;
      state.network = network;
      state.ledger = ledger;
      applyMeta();
      renderNetwork();
      renderLedger();
      updateLedgerPills();
    } catch (err) {
      showError("Failed to load console data: " + err.message);
    }
  }

  function applyMeta() {
    const meta = state.meta;
    $("#footer-version").textContent = meta.name + " v" + meta.version;
    $("#mode-badge").textContent = meta.mode === "simulator" ? "Simulator mode" : meta.mode;

    const select = $("#scenario-select");
    select.textContent = "";
    meta.scenarios.forEach((sc) => {
      const opt = document.createElement("option");
      opt.value = sc.name;
      opt.textContent = sc.label;
      select.appendChild(opt);
    });
    select.value = meta.defaults.scenario;
    updateScenarioDesc();

    const chips = $("#sample-tasks");
    chips.textContent = "";
    meta.sample_tasks.forEach((t) => {
      const btn = el("button", "chip", t.label);
      btn.type = "button";
      btn.title = t.text;
      btn.addEventListener("click", () => {
        $("#task-input").value = t.text;
      });
      chips.appendChild(btn);
    });
  }

  function updateScenarioDesc() {
    if (!state.meta) return;
    const name = $("#scenario-select").value;
    const sc = state.meta.scenarios.find((s) => s.name === name);
    $("#scenario-desc").textContent = sc ? sc.description : "";
  }

  function updateLedgerPills() {
    const len = state.network && state.network.ledger ? state.network.ledger.length : 0;
    const head = state.network && state.network.ledger ? state.network.ledger.head_hash : "";
    const pill = $("#ledger-head-pill");
    pill.textContent = "ledger " + (len > 0 ? "#" + len + " · " + shortHash(head) : "empty");
  }

  /* ---------- run ---------- */
  async function runTask() {
    const task = $("#task-input").value.trim();
    if (task.length < 3) {
      showError("Enter a task with at least 3 characters.");
      return;
    }
    showError("");
    const btn = $("#run-btn");
    const label = btn.querySelector(".btn-label");
    btn.disabled = true;
    label.textContent = "Routing · verifying · signing ledger…";

    const body = {
      task,
      scenario: $("#scenario-select").value,
      seed: parseInt($("#seed-input").value, 10) || 0,
      quality: parseFloat($("#w-quality").value),
      latency: parseFloat($("#w-latency").value),
      cost: parseFloat($("#w-cost").value),
      verify: $("#verify-toggle").checked,
    };

    try {
      const data = await api("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      state.result = data.result;
      state.network = data.network;
      renderResult(data.result);
      renderNetwork();
      updateLedgerPills();
      const ledger = await api("/api/ledger?limit=100");
      state.ledger = ledger;
      renderLedger();
      $("#empty-state").hidden = true;
      $("#result-root").hidden = false;
    } catch (err) {
      showError("Run failed: " + err.message);
    } finally {
      btn.disabled = false;
      label.textContent = "Run agent task";
    }
  }

  /* ---------- result rendering ---------- */
  function addPill(parent, text, cls) {
    parent.appendChild(el("span", "pill " + (cls || ""), text));
    return parent;
  }

  function claimsRow(claims) {
    const wrap = el("div", "claim-list");
    (claims || []).forEach((c) => {
      const cls = String(c).startsWith("FAB-") ? "claim fab" : "claim";
      wrap.appendChild(el("span", cls, c));
    });
    return wrap;
  }

  function answerBox(opts) {
    const box = el("div", "answer-box " + (opts.className || ""));
    const label = el("div", "answer-label");
    label.appendChild(el("span", "", opts.label));
    if (opts.rightLabel) label.appendChild(el("span", "", opts.rightLabel));
    box.appendChild(label);

    const line = el("div", "subnet-line");
    line.appendChild(el("span", "subnet-pill", "SN" + opts.resp.netuid + " · " + opts.resp.subnet_name));
    line.appendChild(el("span", "subnet-pill thin", "uid " + opts.resp.uid));
    line.appendChild(el("span", "hint-inline", fmtNum(opts.resp.latency_ms, 0) + " ms · " + Number(opts.resp.cost_tao).toFixed(4) + " τ"));
    box.appendChild(line);
    box.appendChild(el("div", "answer-text", opts.resp.text));
    box.appendChild(claimsRow(opts.resp.claims));
    return box;
  }

  function renderResult(result) {
    const root = $("#result-root");
    root.textContent = "";
    const summary = result.summary;

    // header
    const header = el("div", "result-header");
    const taskBox = el("div", "result-task");
    taskBox.appendChild(el("h2", "", "Agent run"));
    taskBox.appendChild(el("p", "", result.task));
    header.appendChild(taskBox);
    const metaBox = el("div", "result-meta");
    metaBox.appendChild(el("span", "pill pill-net", "task " + result.task_id));
    metaBox.appendChild(el("span", "pill pill-net", "scenario " + result.scenario));
    metaBox.appendChild(el("span", "pill pill-net", "seed " + result.seed));
    if (summary.outliers_flagged && summary.outliers_flagged.length) {
      metaBox.appendChild(el("span", "pill pill-warn", "outlier SN" + summary.outliers_flagged.join(", SN")));
    }
    if (summary.quarantined && summary.quarantined.length) {
      metaBox.appendChild(el("span", "pill pill-danger", "quarantined SN" + summary.quarantined.join(", SN")));
    }
    header.appendChild(metaBox);
    root.appendChild(header);

    // summary cards
    const grid = el("div", "summary-grid");
    const allVerified = summary.verified_steps === summary.steps;
    const verdictText = Object.entries(summary.verdicts || {})
      .map(([k, v]) => k + " " + v)
      .join(" · ");
    addStat(grid, "Steps verified", summary.verified_steps + "/" + summary.steps, verdictText || "verification off", allVerified ? "good" : "warn");
    addStat(grid, "Mean confidence", Number(summary.mean_confidence || 0).toFixed(2), "quorum-weighted", "accent");
    addStat(grid, "Simulated latency", fmtNum(summary.total_latency_ms, 0) + " ms", "incl. verification rounds", "");
    addStat(grid, "Cost", Number(summary.total_cost_tao).toFixed(4) + " τ", "modeled TAO estimate", "");
    addStat(
      grid,
      "Distinct subnets",
      String(summary.distinct_subnet_count),
      (summary.distinct_subnets || []).map((n) => "SN" + n).join(" "),
      ""
    );
    addStat(grid, "Ledger head", shortHash(result.ledger_head), "hash-chained", "mono");
    root.appendChild(grid);

    // pipeline
    const pipeline = el("div", "pipeline");
    result.steps.forEach((step, idx) => {
      if (idx > 0) pipeline.appendChild(el("span", "arrow", "→"));
      const chip = el("span", "pipe-step");
      chip.appendChild(el("span", "dot"));
      chip.appendChild(el("span", "", step.capability.toUpperCase()));
      pipeline.appendChild(chip);
    });
    root.appendChild(pipeline);

    // steps
    result.steps.forEach((step) => root.appendChild(renderStep(step)));
  }

  function addStat(grid, label, value, sub, cls) {
    const card = el("div", "stat-card " + (cls || ""));
    card.appendChild(el("div", "label", label));
    card.appendChild(el("div", "value", value));
    card.appendChild(el("div", "sub", sub));
    grid.appendChild(card);
  }

  function renderStep(step) {
    const v = step.verification;
    const verdict = v ? v.verdict : "NO_VERIFY";
    const card = el("div", "step-card verdict-" + verdictClass(verdict));

    const head = el("div", "step-head");
    const titleWrap = el("div", "");
    const title = el("div", "step-title");
    title.appendChild(el("span", "step-index", "#" + (step.index + 1)));
    title.appendChild(el("h3", "", step.title));
    title.appendChild(el("span", "cap-tag", step.capability));
    titleWrap.appendChild(title);
    titleWrap.appendChild(el("p", "step-objective", step.objective));
    head.appendChild(titleWrap);

    const badges = el("div", "step-badges");
    badges.appendChild(el("span", "verdict " + (verdict || "NO_VERIFY"), verdict));
    if (v) {
      badges.appendChild(el("span", "pill pill-muted", "support " + v.support + "/" + v.total_checked));
      badges.appendChild(el("span", "pill pill-net", "conf " + Number(v.confidence).toFixed(2)));
      if (v.outlier_netuid !== null && v.outlier_netuid !== undefined) {
        badges.appendChild(el("span", "pill pill-danger", "outlier SN" + v.outlier_netuid));
      }
    }
    head.appendChild(badges);
    card.appendChild(head);

    if (step.error && !step.adopted) {
      card.appendChild(el("p", "hint", "Step failed: " + step.error));
      return stepFoot(card, step);
    }

    const primary = step.primary;
    const adopted = step.adopted;
    const grid = el("div", "answer-grid");
    if (primary) {
      const replaced = adopted && (adopted.netuid !== primary.netuid || adopted.uid !== primary.uid);
      grid.appendChild(
        answerBox({
          label: replaced ? "Primary response — rejected" : "Primary response",
          className: replaced ? "rejected" : adopted ? "adopted" : "",
          resp: primary,
        })
      );
      if (replaced && adopted) {
        grid.appendChild(
          answerBox({
            label: "Adopted consensus",
            className: "adopted",
            resp: adopted,
            rightLabel: "replaced primary SN" + primary.netuid,
          })
        );
      } else if (v) {
        const summaryBox = el("div", "answer-box");
        summaryBox.appendChild(el("div", "answer-label", "Verification summary"));
        summaryBox.appendChild(
          el(
            "div",
            "answer-text",
            (adopted || primary).netuid === primary.netuid && !replaced
              ? "Primary answer " + (verdict === "ACCEPTED" ? "matched" : "could not be confirmed by") + " independent subnets. Support " + v.support + " of " + v.total_checked + " sources · similarity to adopted " + Number(v.primary_similarity_to_adopted).toFixed(2) + "."
              : "No majority formed; primary returned at low confidence."
          )
        );
        if (v.notes && v.notes.length) {
          const notes = el("ul", "notes");
          v.notes.forEach((n) => notes.appendChild(el("li", "", n)));
          summaryBox.appendChild(notes);
        }
        grid.appendChild(summaryBox);
      }
    }
    card.appendChild(grid);

    if (v) {
      const checksWrap = el("div", "checks");
      checksWrap.appendChild(el("div", "checks-title", "Independent checks (distinct subnet per vote)"));
      (v.checks || []).forEach((c) => checksWrap.appendChild(renderCheck(c)));
      card.appendChild(checksWrap);
    } else if (adopted) {
      card.appendChild(el("p", "hint", "Cross-subnet verification was disabled for this run."));
    }

    if (step.attempts && (step.attempts.length > 1 || step.attempts.some((a) => a.status !== "ok"))) {
      const warn = el("div", "attempts-warn");
      step.attempts.forEach((a) => {
        warn.appendChild(
          el("span", "attempt-chip " + (a.status === "ok" ? "ok" : ""), "SN" + a.netuid + "/uid" + a.uid + " · " + a.status)
        );
      });
      card.appendChild(warn);
    }

    if (step.candidates && step.candidates.length) {
      card.appendChild(renderCandidates(step));
    }

    return stepFoot(card, step);
  }

  function renderCheck(check) {
    const row = el("div", "check-row");
    const name = el("div", "check-name");
    name.appendChild(el("span", "subnet-pill", "SN" + check.netuid));
    name.appendChild(el("span", "", check.subnet_name));
    row.appendChild(name);

    row.appendChild(el("span", "check-role", check.role));

    const sim = Number(check.similarity_to_adopted || 0);
    const barWrap = el("div", "sim-bar-wrap");
    const bar = el("div", "sim-bar");
    const fill = el("span", sim < 0.4 ? "low" : "");
    fill.style.width = Math.max(2, Math.min(100, sim * 100)) + "%";
    bar.appendChild(fill);
    barWrap.appendChild(bar);
    barWrap.appendChild(el("span", "sim-val", sim.toFixed(2)));
    row.appendChild(barWrap);

    let tagText = "DISSENT";
    let tagCls = "no";
    if (check.status !== "ok") {
      tagText = check.status.toUpperCase();
      tagCls = "skip";
    } else if (check.agrees_with_adopted) {
      tagText = "AGREE";
      tagCls = "yes";
    }
    row.appendChild(el("span", "agree-tag " + tagCls, tagText));
    return row;
  }

  function renderCandidates(step) {
    const details = el("details", "candidates");
    details.appendChild(el("summary", "", "Routing candidates · top " + step.candidates.length + " endpoint scores"));
    const table = el("table", "cand-table");
    const thead = el("thead");
    const hrow = el("tr");
    ["#", "subnet", "uid", "score", "quality", "reliab.", "lat (ms)", "cost τ", "state"].forEach((h) => hrow.appendChild(el("th", "", h)));
    thead.appendChild(hrow);
    table.appendChild(thead);
    const tbody = el("tbody");
    const chosen = step.adopted;
    step.candidates.forEach((c, i) => {
      const tr = el("tr", c.excluded ? "excluded" : chosen && c.netuid === chosen.netuid && c.uid === chosen.uid ? "chosen" : "");
      tr.appendChild(el("td", "", i + 1));
      tr.appendChild(el("td", "", "SN" + c.netuid + " " + c.subnet_name));
      tr.appendChild(el("td", "", c.uid));
      const scoreCell = el("td", "score-cell");
      const sb = el("div", "score-bar");
      const sf = el("span", "");
      sf.style.width = Math.max(2, Math.min(100, c.score * 100)) + "%";
      sb.appendChild(sf);
      scoreCell.appendChild(sb);
      scoreCell.appendChild(el("span", "", c.score.toFixed(3)));
      tr.appendChild(scoreCell);
      tr.appendChild(el("td", "", c.quality.toFixed(2)));
      tr.appendChild(el("td", "", c.reliability.toFixed(2)));
      tr.appendChild(el("td", "", fmtNum(c.expected_latency_ms, 0)));
      tr.appendChild(el("td", "", c.expected_cost_tao.toFixed(4)));
      tr.appendChild(el("td", "", c.excluded ? c.excluded : c.trust < 1 ? "trust " + c.trust.toFixed(2) : "ok"));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    details.appendChild(table);
    return details;
  }

  function stepFoot(card, step) {
    const foot = el("div", "step-foot");
    foot.appendChild(
      el("span", "", "latency " + fmtNum(step.step_latency_ms, 0) + " ms · cost " + Number(step.step_cost_tao).toFixed(4) + " τ")
    );
    const ref = el("span", "ledger-ref");
    ref.appendChild(el("span", "", "ledger #" + step.ledger_seq + " · "));
    const strong = el("strong", "", shortHash(step.ledger_hash));
    ref.appendChild(strong);
    foot.appendChild(ref);
    card.appendChild(foot);
    return card;
  }

  /* ---------- ledger ---------- */
  function renderLedger() {
    const list = $("#ledger-list");
    const banner = $("#chain-banner");
    list.textContent = "";
    const records = (state.ledger.records || []).slice().reverse();
    const verification = state.ledger.verification;

    banner.className = "banner";
    if (verification && state.ledger.length > 0) {
      if (verification.valid) {
        banner.classList.add("valid");
        banner.textContent =
          "Chain valid · " + verification.records + " records · head " + shortHash(state.ledger.head_hash) + " · " + verification.reason;
      } else {
        banner.classList.add("invalid");
        banner.textContent = "Chain INVALID at record #" + verification.broken_at + " · " + verification.reason;
      }
    } else {
      banner.textContent = "No ledger records yet — run a task to append provenance records.";
    }

    if (!records.length) {
      list.appendChild(el("div", "banner", "The provenance ledger is empty."));
      return;
    }

    records.forEach((rec) => {
      const item = el("details", "ledger-item");
      const summary = el("summary", "");
      summary.appendChild(el("span", "ledger-seq", "#" + rec.seq));
      const main = el("div", "ledger-main");
      const stepLine = el("div", "ledger-step");
      stepLine.appendChild(el("span", "", rec.step_id));
      stepLine.appendChild(el("span", "cap-tag", rec.capability));
      stepLine.appendChild(el("span", "verdict " + (rec.verdict || "UNVERIFIED"), rec.verdict));
      stepLine.appendChild(el("span", "pill pill-net", rec.chosen_netuid >= 0 ? "SN" + rec.chosen_netuid + " · uid " + rec.chosen_uid : "no answer"));
      main.appendChild(stepLine);
      main.appendChild(el("div", "ledger-sub", rec.timestamp + " · task " + rec.task_id + " · prev " + shortHash(rec.prev_hash)));
      summary.appendChild(main);
      summary.appendChild(el("span", "ledger-hash", shortHash(rec.hash)));
      item.appendChild(summary);
      const pre = el("pre", "ledger-json", JSON.stringify(rec.payload, null, 2));
      item.appendChild(pre);
      list.appendChild(item);
    });
  }

  async function verifyChain() {
    try {
      const data = await api("/api/ledger/verify", { method: "POST" });
      state.ledger.verification = data.verification;
      state.ledger.length = data.length;
      state.ledger.head_hash = data.head_hash;
      renderLedger();
      updateLedgerPills();
    } catch (err) {
      showError("Verify failed: " + err.message);
    }
  }

  /* ---------- network ---------- */
  function renderNetwork() {
    const grid = $("#network-grid");
    grid.textContent = "";
    const network = state.network;
    if (!network) return;
    (network.subnets || []).forEach((s) => {
      const card = el("div", "net-card " + (s.quarantined ? "quarantined" : s.breaker !== "closed" ? "open" : ""));
      const head = el("div", "net-head");
      const left = el("div", "");
      const nameRow = el("div", "net-name");
      nameRow.appendChild(el("span", "subnet-pill", "SN" + s.netuid));
      nameRow.appendChild(el("h3", "", s.name));
      left.appendChild(nameRow);
      left.appendChild(el("div", "net-role", s.role));
      head.appendChild(left);

      const pills = el("div", "step-badges");
      const trustCls = s.quarantined ? "pill-danger" : s.trust < 0.7 ? "pill-warn" : "pill-good";
      pills.appendChild(el("span", "pill " + trustCls, "trust " + Number(s.trust).toFixed(2)));
      if (s.quarantined) pills.appendChild(el("span", "pill pill-danger", "QUARANTINED"));
      else if (s.breaker !== "closed") pills.appendChild(el("span", "pill pill-warn", "breaker " + s.breaker));
      head.appendChild(pills);
      card.appendChild(head);

      const caps = el("div", "cap-grid");
      ["search", "reason", "generate", "verify", "score"].forEach((cap) => {
        const val = s.capabilities[cap] || 0;
        const cell = el("div", "cap-cell");
        cell.appendChild(el("div", "cap-label", cap.slice(0, 3)));
        const bar = el("div", "cap-bar");
        const fill = el("span", "");
        fill.style.width = Math.round(val * 100) + "%";
        bar.appendChild(fill);
        cell.appendChild(bar);
        cell.appendChild(el("div", "cap-val", val.toFixed(2)));
        caps.appendChild(cell);
      });
      card.appendChild(caps);

      const eplist = el("div", "ep-list");
      (s.endpoints || []).forEach((ep) => {
        const row = el("div", "ep-row");
        row.appendChild(el("span", "ep-uid", "uid " + ep.uid));
        const bar = el("div", "ep-bar");
        const fill = el("span", ep.reliability_ewma < 0.7 ? "low" : "");
        fill.style.width = Math.max(2, Math.round(ep.reliability_ewma * 100)) + "%";
        bar.appendChild(fill);
        row.appendChild(bar);
        row.appendChild(el("span", "", fmtNum(ep.latency_ewma_ms, 0) + " ms"));
        row.appendChild(
          el("span", "ep-status " + (ep.last_status === "error" || ep.last_status === "timeout" ? "err" : ""), ep.last_status + " · " + ep.calls + " calls")
        );
        eplist.appendChild(row);
      });
      card.appendChild(eplist);

      const stats = el("div", "net-stats");
      stats.appendChild(el("span", "", "calls " + s.calls));
      stats.appendChild(el("span", "", "ok " + s.successes));
      stats.appendChild(el("span", "", "outliers " + s.outliers_flagged));
      stats.appendChild(el("span", "", "dissents " + s.dissents_flagged));
      stats.appendChild(el("span", "", s.last_status));
      card.appendChild(stats);
      grid.appendChild(card);
    });
  }

  /* ---------- reset ---------- */
  async function resetRuntime() {
    showError("");
    try {
      const data = await api("/api/reset", { method: "POST" });
      state.network = data.network;
      state.result = null;
      const ledger = await api("/api/ledger?limit=100");
      state.ledger = ledger;
      renderNetwork();
      renderLedger();
      updateLedgerPills();
      $("#result-root").hidden = true;
      $("#result-root").textContent = "";
      $("#empty-state").hidden = false;
    } catch (err) {
      showError("Reset failed: " + err.message);
    }
  }

  /* ---------- wiring ---------- */
  document.addEventListener("DOMContentLoaded", () => {
    init();

    document.querySelectorAll(".tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        const target = tab.getAttribute("data-tab");
        state.activeTab = target;
        document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));
        document.querySelectorAll(".tab-panel").forEach((p) => {
          p.hidden = p.id !== "tab-" + target;
        });
      });
    });

    $("#scenario-select").addEventListener("change", updateScenarioDesc);
    $("#run-btn").addEventListener("click", runTask);
    $("#reset-btn").addEventListener("click", resetRuntime);
    $("#verify-btn").addEventListener("click", verifyChain);
    $("#task-input").addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") runTask();
    });

    [["w-quality", "w-quality-out"], ["w-latency", "w-latency-out"], ["w-cost", "w-cost-out"]].forEach(([id, outId]) => {
      const input = document.getElementById(id);
      const out = document.getElementById(outId);
      const sync = () => {
        out.textContent = Number(input.value).toFixed(2);
      };
      input.addEventListener("input", sync);
      sync();
    });
  });
})();
