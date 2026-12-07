(() => {
  const state = {
    lpFile: null,
    ggFile: null,
    sessionId: null,
    data: null,
    resolutions: {},
    excludedIds: new Set(),
  };

  const lpInput = document.getElementById("lp-file");
  const ggInput = document.getElementById("gg-file");
  const lpDropzone = document.getElementById("lp-dropzone");
  const ggDropzone = document.getElementById("gg-dropzone");
  const lpFilename = document.getElementById("lp-filename");
  const ggFilename = document.getElementById("gg-filename");
  const includeFolder = document.getElementById("include-folder");
  const analyzeBtn = document.getElementById("analyze-btn");
  const errorBanner = document.getElementById("error-banner");
  const resultsSection = document.getElementById("results-section");
  const statsGrid = document.getElementById("stats-grid");
  const exportSummary = document.getElementById("export-summary");
  const conflictWarning = document.getElementById("conflict-warning");
  const exportBtn = document.getElementById("export-btn");
  const clearBtn = document.getElementById("clear-btn");
  const exportNotesBtn = document.getElementById("export-notes-btn");
  const searchInput = document.getElementById("search-input");
  const sourceFilter = document.getElementById("source-filter");

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showError(msg) {
    errorBanner.textContent = msg;
    errorBanner.classList.remove("hidden");
  }

  function clearError() {
    errorBanner.textContent = "";
    errorBanner.classList.add("hidden");
  }

  function updateAnalyzeButton() {
    analyzeBtn.disabled = !(state.lpFile || state.ggFile);
  }

  function bindDropzone(dropzone, input, labelEl, key) {
    input.addEventListener("change", () => {
      const file = input.files[0] || null;
      state[key] = file;
      labelEl.textContent = file ? file.name : "Click or drop CSV";
      dropzone.classList.toggle("loaded", Boolean(file));
      updateAnalyzeButton();
    });

    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });

    dropzone.addEventListener("dragleave", () => {
      dropzone.classList.remove("dragover");
    });

    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      const file = e.dataTransfer.files[0];
      if (file) {
        state[key] = file;
        labelEl.textContent = file.name;
        dropzone.classList.add("loaded");
        updateAnalyzeButton();
      }
    });
  }

  bindDropzone(lpDropzone, lpInput, lpFilename, "lpFile");
  bindDropzone(ggDropzone, ggInput, ggFilename, "ggFile");

  // Tabs
  document.querySelectorAll(".tab").forEach((tabBtn) => {
    tabBtn.addEventListener("click", () => {
      const target = tabBtn.dataset.tab;
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      tabBtn.classList.add("active");
      document.getElementById(`panel-${target}`).classList.add("active");
    });
  });

  analyzeBtn.addEventListener("click", async () => {
    clearError();
    analyzeBtn.disabled = true;
    analyzeBtn.textContent = "Analyzing...";

    try {
      const form = new FormData();
      if (state.lpFile) form.append("lastpass_file", state.lpFile);
      if (state.ggFile) form.append("google_file", state.ggFile);
      form.append("include_folder_in_note", includeFolder.checked ? "true" : "false");

      const res = await fetch("/api/analyze", { method: "POST", body: form });
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.detail || "Failed to analyze CSV files.");
      }

      state.sessionId = payload.session_id;
      state.data = payload;
      state.resolutions = {};
      state.excludedIds = new Set();
      payload.conflicts.forEach((c) => {
        state.resolutions[c.id] = c.resolution || "unresolved";
      });

      renderAll();
      resultsSection.classList.remove("hidden");

      // Default to Merged tab if there are no conflicts
      const defaultTab = payload.conflicts.length > 0 ? "conflicts" : "merged";
      document.querySelector(`.tab[data-tab="${defaultTab}"]`).click();
    } catch (err) {
      showError(err.message);
    } finally {
      analyzeBtn.disabled = !(state.lpFile || state.ggFile);
      analyzeBtn.textContent = "Analyze & Merge";
    }
  });

  function renderAll() {
    renderStats();
    renderConflicts();
    renderMergedTable();
    renderSecureNotes();
    renderReview();
    updateExportSummary();
  }

  function renderStats() {
    const s = state.data.stats;
    const cards = [
      { label: "Google Entries", value: s.google_total },
      { label: "LastPass Logins", value: s.lastpass_total },
      { label: "Duplicates Removed", value: s.exact_duplicates_removed + s.within_source_duplicates_removed },
      { label: "Conflicts to Review", value: s.conflicts_count },
      { label: "Secure Notes Separated", value: s.lastpass_secure_notes },
      { label: "Merged Base Entries", value: s.merged_total },
    ];
    statsGrid.innerHTML = cards
      .map(
        (c) => `
      <div class="stat-card">
        <div class="stat-value">${c.value}</div>
        <div class="stat-label">${escapeHtml(c.label)}</div>
      </div>`
      )
      .join("");

    document.getElementById("badge-conflicts").textContent = state.data.conflicts.length;
    document.getElementById("badge-merged").textContent = state.data.entries.length;
    document.getElementById("badge-notes").textContent = state.data.secure_notes.length;
    document.getElementById("badge-review").textContent = state.data.review.issues.length;
  }

  function updateExportSummary() {
    const conflicts = state.data.conflicts;
    const unresolved = conflicts.filter(
      (c) => !state.resolutions[c.id] || state.resolutions[c.id] === "unresolved"
    ).length;

    let resolvedAdded = 0;
    conflicts.forEach((c) => {
      const r = state.resolutions[c.id] || "unresolved";
      resolvedAdded += r === "keep_both" ? 2 : 1;
    });

    const keptBase = state.data.entries.length - state.excludedIds.size;
    exportSummary.textContent = `Ready to export ${keptBase + resolvedAdded} entries to Google CSV`;
    conflictWarning.textContent =
      unresolved > 0
        ? `${unresolved} unresolved conflict(s) will default to "Keep Google" unless changed.`
        : conflicts.length > 0
        ? "All conflicts resolved."
        : "No conflicts detected.";
  }

  function renderConflicts() {
    const container = document.getElementById("conflicts-list");
    const toolbar = document.getElementById("conflicts-toolbar");
    const conflicts = state.data.conflicts;

    if (conflicts.length === 0) {
      toolbar.classList.add("hidden");
      container.innerHTML = `<div class="empty-state">No conflicting passwords found between Google and LastPass.</div>`;
      return;
    }

    toolbar.classList.remove("hidden");
    container.innerHTML = conflicts
      .map((c) => {
        const res = state.resolutions[c.id] || "unresolved";
        return `
        <div class="conflict-card" data-conflict-id="${escapeHtml(c.id)}">
          <div class="conflict-header">
            <div>
              <strong>${escapeHtml(c.domain || c.normalized_url)}</strong>
              <span class="muted"> &mdash; ${escapeHtml(c.username || "(no username)")}</span>
            </div>
            <span class="pill ${res === "unresolved" ? "pill-medium" : "pill-merged"}">
              ${escapeHtml(res === "unresolved" ? "Needs review" : res.replace("_", " "))}
            </span>
          </div>

          <div class="conflict-sides">
            <div class="side-box">
              <h4>Google Password Manager</h4>
              <div><strong>Name:</strong> ${escapeHtml(c.google_entry.name)}</div>
              <div class="pw-row">
                <strong>Password:</strong>
                <span class="mono pw-val" data-masked="${escapeHtml(c.google_entry.password_mask)}" data-raw="${escapeHtml(c.google_entry.password)}">${escapeHtml(c.google_entry.password_mask)}</span>
                <button type="button" class="btn btn-sm toggle-pw">Show</button>
              </div>
              ${c.google_entry.note ? `<div><strong>Note:</strong> ${escapeHtml(c.google_entry.note)}</div>` : ""}
            </div>

            <div class="side-box">
              <h4>LastPass</h4>
              <div><strong>Name:</strong> ${escapeHtml(c.lastpass_entry.name)}</div>
              <div class="pw-row">
                <strong>Password:</strong>
                <span class="mono pw-val" data-masked="${escapeHtml(c.lastpass_entry.password_mask)}" data-raw="${escapeHtml(c.lastpass_entry.password)}">${escapeHtml(c.lastpass_entry.password_mask)}</span>
                <button type="button" class="btn btn-sm toggle-pw">Show</button>
              </div>
              ${c.lastpass_entry.folder ? `<div><strong>Folder:</strong> ${escapeHtml(c.lastpass_entry.folder)}</div>` : ""}
              ${c.lastpass_entry.note ? `<div><strong>Note:</strong> ${escapeHtml(c.lastpass_entry.note)}</div>` : ""}
            </div>
          </div>

          <div class="conflict-choices">
            ${["keep_google", "keep_lastpass", "keep_both"]
              .map((opt) => {
                const label =
                  opt === "keep_google"
                    ? "Keep Google"
                    : opt === "keep_lastpass"
                    ? "Keep LastPass"
                    : "Keep Both";
                return `
                <label class="choice-pill ${res === opt ? "selected" : ""}">
                  <input type="radio" name="res-${escapeHtml(c.id)}" value="${opt}" ${res === opt ? "checked" : ""} />
                  <span>${label}</span>
                </label>`;
              })
              .join("")}
          </div>
        </div>`;
      })
      .join("");

    container.querySelectorAll(".toggle-pw").forEach((btn) => {
      btn.addEventListener("click", () => {
        const span = btn.previousElementSibling;
        const showing = btn.textContent === "Hide";
        span.textContent = showing ? span.dataset.masked : span.dataset.raw;
        btn.textContent = showing ? "Show" : "Hide";
      });
    });

    container.querySelectorAll('input[type="radio"]').forEach((radio) => {
      radio.addEventListener("change", (e) => {
        const card = e.target.closest(".conflict-card");
        const cid = card.dataset.conflictId;
        state.resolutions[cid] = e.target.value;
        renderConflicts();
        updateExportSummary();
      });
    });
  }

  document.querySelectorAll("[data-bulk]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.data) return;
      const choice = btn.dataset.bulk;
      state.data.conflicts.forEach((c) => {
        state.resolutions[c.id] = choice;
      });
      renderConflicts();
      updateExportSummary();
    });
  });

  function renderMergedTable() {
    const tbody = document.getElementById("merged-tbody");
    const q = searchInput.value.trim().toLowerCase();
    const src = sourceFilter.value;

    const filtered = state.data.entries.filter((e) => {
      if (src !== "all" && e.source !== src) return false;
      if (!q) return true;
      return (
        e.name.toLowerCase().includes(q) ||
        e.domain.toLowerCase().includes(q) ||
        e.url.toLowerCase().includes(q) ||
        e.username.toLowerCase().includes(q) ||
        e.folder.toLowerCase().includes(q)
      );
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted">No matching entries.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map((e) => {
        const checked = !state.excludedIds.has(e.id);
        return `
        <tr>
          <td><input type="checkbox" class="keep-cb" data-id="${escapeHtml(e.id)}" ${checked ? "checked" : ""} /></td>
          <td><strong>${escapeHtml(e.name)}</strong></td>
          <td>
            <div>${escapeHtml(e.domain || "-")}</div>
            <div class="muted" style="max-width:240px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(e.url)}">${escapeHtml(e.url)}</div>
          </td>
          <td>${escapeHtml(e.username || "-")}</td>
          <td class="mono">${escapeHtml(e.password_mask)}</td>
          <td>
            ${e.folder ? `<span class="pill pill-low">${escapeHtml(e.folder)}</span> ` : ""}
            <span class="muted">${escapeHtml(e.note)}</span>
          </td>
          <td><span class="pill pill-${escapeHtml(e.source)}">${escapeHtml(e.source)}</span></td>
        </tr>`;
      })
      .join("");

    tbody.querySelectorAll(".keep-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        const id = cb.dataset.id;
        if (cb.checked) state.excludedIds.delete(id);
        else state.excludedIds.add(id);
        updateExportSummary();
      });
    });
  }

  searchInput.addEventListener("input", renderMergedTable);
  sourceFilter.addEventListener("change", renderMergedTable);

  function renderSecureNotes() {
    const container = document.getElementById("notes-list");
    const notes = state.data.secure_notes;
    exportNotesBtn.disabled = notes.length === 0;

    if (notes.length === 0) {
      container.innerHTML = `<div class="empty-state">No LastPass Secure Notes were found.</div>`;
      return;
    }

    container.innerHTML = notes
      .map(
        (n) => `
      <div class="note-card">
        <div>
          <strong>${escapeHtml(n.name)}</strong>
          ${n.folder ? `<span class="pill pill-low">${escapeHtml(n.folder)}</span>` : ""}
        </div>
        <pre>${escapeHtml(n.extra || "(empty note)")}</pre>
      </div>`
      )
      .join("");
  }

  function renderReview() {
    const r = state.data.review;
    const summaryEl = document.getElementById("review-summary");
    summaryEl.innerHTML = `
      <span class="pill pill-high">Weak / Short: ${r.weak_count}</span>
      <span class="pill pill-medium">Reused Groups: ${r.reused_groups_count} (${r.reused_entries_count} accounts)</span>
      <span class="pill pill-high">Missing Password: ${r.missing_count}</span>
      <span class="pill pill-low">HTTP URLs: ${r.insecure_url_count}</span>
    `;

    const reusedContainer = document.getElementById("reused-groups-container");
    if (r.reused_groups.length > 0) {
      reusedContainer.innerHTML = r.reused_groups
        .map(
          (g) => `
        <div class="reused-card">
          <strong>Reused Password (<span class="mono">${escapeHtml(g.password_mask)}</span>) &mdash; ${g.count} accounts</strong>
          <div class="muted" style="margin-top:6px;">
            ${g.entries.map((e) => `${escapeHtml(e.name)} (${escapeHtml(e.username || "no user")})`).join(" &bull; ")}
          </div>
        </div>`
        )
        .join("");
    } else {
      reusedContainer.innerHTML = "";
    }

    const tbody = document.getElementById("review-tbody");
    if (r.issues.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted">No password issues detected!</td></tr>`;
      return;
    }

    tbody.innerHTML = r.issues
      .map(
        (i) => `
      <tr>
        <td><span class="pill pill-${escapeHtml(i.severity)}">${escapeHtml(i.severity)}</span></td>
        <td>${escapeHtml(i.category)}</td>
        <td><strong>${escapeHtml(i.name)}</strong> <span class="muted">${escapeHtml(i.domain)}</span></td>
        <td>${escapeHtml(i.username || "-")}</td>
        <td>${escapeHtml(i.detail)}</td>
      </tr>`
      )
      .join("");
  }

  async function triggerDownload(url, bodyObj, fallbackFilename) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bodyObj),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Export failed.");
    }
    const blob = await res.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = fallbackFilename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(objUrl);
  }

  exportBtn.addEventListener("click", async () => {
    if (!state.sessionId) return;
    clearError();
    try {
      await triggerDownload(
        "/api/export",
        {
          session_id: state.sessionId,
          resolutions: state.resolutions,
          default_resolution: "keep_google",
          excluded_ids: Array.from(state.excludedIds),
        },
        "google_passwords_merged.csv"
      );
    } catch (err) {
      showError(err.message);
    }
  });

  exportNotesBtn.addEventListener("click", async () => {
    if (!state.sessionId) return;
    clearError();
    try {
      await triggerDownload(
        "/api/export-notes",
        { session_id: state.sessionId },
        "lastpass_secure_notes.csv"
      );
    } catch (err) {
      showError(err.message);
    }
  });

  clearBtn.addEventListener("click", async () => {
    if (state.sessionId) {
      await fetch(`/api/session/${state.sessionId}`, { method: "DELETE" }).catch(() => {});
    }
    state.sessionId = null;
    state.data = null;
    state.lpFile = null;
    state.ggFile = null;
    state.resolutions = {};
    state.excludedIds = new Set();
    lpInput.value = "";
    ggInput.value = "";
    lpFilename.textContent = "Click or drop LastPass export (.csv)";
    ggFilename.textContent = "Click or drop Google export (.csv)";
    lpDropzone.classList.remove("loaded");
    ggDropzone.classList.remove("loaded");
    resultsSection.classList.add("hidden");
    updateAnalyzeButton();
    clearError();
  });
})();
