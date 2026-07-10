// Agent Loop Studio — Flight Instrument SPA
const state = {
  currentPanel: 'overview',
  pollingInterval: null,
  data: null,
  features: [],
  fileTree: null,
};

document.addEventListener('DOMContentLoaded', () => {
  setupNavigation();
  fetchState();
  startPolling();
});

function setupNavigation() {
  document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      state.currentPanel = btn.dataset.panel;
      renderPanel();
    });
  });
}

function startPolling() {
  state.pollingInterval = setInterval(fetchState, 2000);
}

// ── Data ──────────────────────────────────────────────

async function fetchState() {
  try {
    const res = await fetch('/api/state');
    const data = await res.json();
    if (data.error) { renderEmptyState(data.error); return; }

    const wasRunning = state.data?.running;
    state.data = data;

    // Cache features from state response (no separate fetch needed)
    if (data.features?.list) {
      state.features = data.features.list;
    }

    updateTopBar();
    renderPanel();

    // Adjust polling rate based on running state
    clearInterval(state.pollingInterval);
    const rate = data.running ? 2000 : 30000;
    state.pollingInterval = setInterval(fetchState, rate);

    // Animate scan line on state change
    if (data.running !== wasRunning || data.running) {
      const scan = document.getElementById('scan-line');
      if (data.running) {
        scan.classList.add('active');
      } else {
        scan.classList.remove('active');
      }
    }
  } catch (err) {
    console.error('fetchState:', err);
  }
}

function updateTopBar() {
  const d = state.data;
  document.getElementById('project-name').textContent = d.project;

  const iter = document.getElementById('iteration-info');
  const pct = d.features.total > 0 ? Math.round((d.features.passing / d.features.total) * 100) : 0;
  iter.textContent = `${d.features.passing}/${d.features.total} · ${pct}% · S${d.session_count}`;

  const badge = document.getElementById('status-badge');
  badge.className = 'badge';
  if (d.running) {
    badge.classList.add('running');
    badge.textContent = '◉ Running';
  } else if (d.features.pending === 0 && d.features.total > 0) {
    badge.classList.add('complete');
    badge.textContent = '◆ Complete';
  } else {
    badge.classList.add('idle');
    badge.textContent = '◻ Idle';
  }
}

// ── Panel Router ──────────────────────────────────────

function renderPanel() {
  if (!state.data) return;
  switch (state.currentPanel) {
    case 'overview': renderOverview(); break;
    case 'features': renderFeatures(); break;
    case 'files': renderFiles(); break;
    case 'timeline': renderTimeline(); break;
    case 'artifacts': renderArtifacts(); break;
    case 'settings': renderSettings(); break;
  }
}

// ── Overview ──────────────────────────────────────────

function renderOverview() {
  const d = state.data;
  const f = d.features;
  const pct = f.total > 0 ? Math.round((f.passing / f.total) * 100) : 0;

  document.getElementById('main-content').innerHTML = `
    <div class="summary-cards">
      <div class="card"><span class="value">${f.total}</span><span class="label">Features</span></div>
      <div class="card"><span class="value green">${f.passing}</span><span class="label">Passing</span></div>
      <div class="card"><span class="value amber">${f.pending}</span><span class="label">Pending</span></div>
      <div class="card"><span class="value blue">${pct}%</span><span class="label">Complete</span></div>
      <div class="card"><span class="value">${d.session_count}</span><span class="label">Sessions</span></div>
    </div>

    <div class="progress-section">
      <span>Progress</span>
      <div class="progress-bar-wrap">
        <div class="progress-bar ${pct === 100 ? 'green' : 'amber'}" style="width:${pct}%"></div>
      </div>
    </div>

    ${d.current_feature ? `<p style="color:var(--text-dim);font-size:0.82rem;margin-bottom:8px;font-family:var(--font-mono)">Next ▸ <span style="color:var(--amber)">${d.current_feature}</span> ${d.estimated_remaining ? '· ⏱ ' + d.estimated_remaining : ''}</p>` : ''}

    <div class="bottom-panels">
      <div class="log-panel"><h3>Session Log</h3><div id="session-log">—</div></div>
      <div class="log-panel"><h3>Git History</h3><div id="git-log">—</div></div>
    </div>
  `;

  // Async sub-fetches (don't block the main render)
  fetch('/api/timeline').then(r => r.json()).then(sessions => {
    const el = document.getElementById('session-log');
    if (!el) return;
    const recent = sessions.slice(-5).reverse();
    el.innerHTML = recent.length === 0
      ? '<div class="log-entry" style="color:var(--text-muted)">No sessions yet</div>'
      : recent.map(s => `<div class="log-entry"><span style="color:var(--text-muted)">${s.timestamp?.slice(0,16)||'?'}</span> ${s.feature?`<span style="color:var(--amber)">${s.feature}</span>`:''} ${s.agent?`<span style="color:var(--text-dim)">${s.agent}</span>`:''}</div>`).join('');
  });

  fetch('/api/git-log').then(r => r.json()).then(commits => {
    const el = document.getElementById('git-log');
    if (!el) return;
    const recent = commits.slice(0, 6);
    el.innerHTML = recent.length === 0
      ? '<div class="git-entry" style="color:var(--text-muted)">No commits</div>'
      : recent.map(c => `<div class="git-entry"><span class="git-hash">${c.hash.slice(0,7)}</span>${c.message}</div>`).join('');
  });
}

// ── Features (SYNCHRONOUS — no separate fetch) ────────

function renderFeatures() {
  const d = state.data;
  const features = state.features;

  if (!features.length) {
    document.getElementById('main-content').innerHTML = '<div class="loading">No features loaded.</div>';
    return;
  }

  const groups = {};
  features.forEach(f => {
    const cat = f.category || 'other';
    if (!groups[cat]) groups[cat] = [];
    groups[cat].push(f);
  });

  const currentId = d.current_feature;
  const running = d.running;

  let html = '';
  for (const [cat, items] of Object.entries(groups)) {
    const passCount = items.filter(f => f.passes).length;
    html += `<div class="feature-group"><h3>${cat} <span style="color:var(--amber)">${passCount}/${items.length}</span></h3>`;
    items.forEach(f => {
      const isPass = f.passes;
      const isActive = !isPass && f.id === currentId && running;
      const cls = isPass ? 'pass' : (isActive ? 'active' : 'pending');
      html += `
        <div class="feature-item" onclick="this.classList.toggle('expanded')">
          <span class="feature-status ${cls}"><svg width="8" height="8"><circle class="dot" cx="4" cy="4" r="3.5"/></svg></span>
          <div class="feature-body">
            <span class="feature-id">${f.id}</span>
            <span class="feature-desc">${esc(f.description)}</span>
            <div class="feature-steps">${(f.steps||[]).map((s,i) => `${i+1}. ${esc(s)}`).join('<br>')}</div>
          </div>
        </div>`;
    });
    html += '</div>';
  }
  document.getElementById('main-content').innerHTML = html;
}

// ── Files (expandable tree) ───────────────────────────

function renderFiles() {
  document.getElementById('main-content').innerHTML = `
    <div class="section-header">Project Files</div>
    <div id="file-tree-container" class="file-tree">Loading…</div>
  `;
  fetch('/api/files').then(r => r.json()).then(data => {
    const el = document.getElementById('file-tree-container');
    if (!el) return;
    if (!data.root) { el.innerHTML = '<span style="color:var(--text-muted)">No files found.</span>'; return; }
    el.innerHTML = renderTreeNode(data.root, 0);
  });
}

function renderTreeNode(node, depth) {
  if (node.type === 'file') {
    const sizeStr = node.size > 1024 ? `${(node.size/1024).toFixed(1)}k` : `${node.size}b`;
    return `<div class="tree-row" style="padding-left:${depth*16}px" data-file="${esc(node.name)}">
      <span class="tree-icon">${fileIcon(node.name)}</span>
      <span class="tree-name">${esc(node.name)}</span>
      <span class="tree-size">${sizeStr}</span>
    </div>`;
  }

  const id = 'tn_' + Math.random().toString(36).slice(2,8);
  return `
    <div class="tree-node">
      <div class="tree-row" style="padding-left:${depth*16}px" onclick="toggleTreeNode('${id}')">
        <span class="tree-toggle open" id="${id}_toggle">▶</span>
        <span class="tree-icon">▦</span>
        <span class="tree-name dir">${esc(node.name)}/</span>
      </div>
      <div class="tree-children" id="${id}">
        ${(node.children||[]).map(c => renderTreeNode(c, depth+1)).join('')}
      </div>
    </div>`;
}

function toggleTreeNode(id) {
  const children = document.getElementById(id);
  const toggle = document.getElementById(id + '_toggle');
  if (!children || !toggle) return;
  children.classList.toggle('collapsed');
  toggle.classList.toggle('open');
}

function fileIcon(name) {
  const ext = name.split('.').pop();
  const map = { js:'🟨', ts:'🟦', py:'🟦', html:'🟧', css:'🟪', json:'📋', md:'📝', yaml:'⚙️', yml:'⚙️', toml:'⚙️', sh:'⚡', gitignore:'⚙️', txt:'📄' };
  return map[ext] || '📄';
}

// ── Timeline ──────────────────────────────────────────

function renderTimeline() {
  const features = state.features;
  if (!features.length) {
    document.getElementById('main-content').innerHTML = '<div class="loading">No features.</div>';
    return;
  }
  const sorted = [...features].sort((a,b) => a.id.localeCompare(b.id));
  const d = state.data;
  let html = '<div class="section-header">Completion Timeline</div>';
  sorted.forEach(f => {
    const cls = f.passes ? 'done' : (f.id === d.current_feature && d.running ? 'current' : 'pending');
    html += `<div class="timeline-row">
      <span class="timeline-label">${f.id} ${esc(f.description.slice(0,35))}</span>
      <span class="timeline-dot ${cls}"><svg width="8" height="8"><circle class="dot" cx="4" cy="4" r="3.5"/></svg></span>
    </div>`;
  });
  document.getElementById('main-content').innerHTML = html;
}

// ── Artifacts ─────────────────────────────────────────

function renderArtifacts() {
  document.getElementById('main-content').innerHTML = `
    <div class="artifact-tabs">
      <button class="artifact-tab active" data-artifact="feature-list">feature_list.json</button>
      <button class="artifact-tab" data-artifact="progress">.claude-progress.txt</button>
      <button class="artifact-tab" data-artifact="init-sh">init.sh</button>
    </div>
    <div class="artifact-content" id="artifact-content">Loading…</div>
  `;
  document.querySelectorAll('.artifact-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.artifact-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      loadArtifact(tab.dataset.artifact);
    });
  });
  loadArtifact('feature-list');
}

function loadArtifact(name) {
  fetch('/api/artifacts').then(r => r.json()).then(data => {
    const el = document.getElementById('artifact-content');
    if (!el) return;
    if (name === 'feature-list') {
      el.textContent = data.feature_list ? JSON.stringify(data.feature_list, null, 2) : '(not found)';
    } else if (name === 'progress') {
      el.textContent = data.progress_log || '(not found)';
    } else {
      el.textContent = data.init_sh || '(not found)';
    }
  });
}

// ── Settings ──────────────────────────────────────────

function renderSettings() {
  fetch('/api/config').then(r => r.json()).then(config => {
    let html = `<div class="section-header">Configuration</div>
      <table class="settings-table"><thead><tr><th>Setting</th><th>Value</th></tr></thead><tbody>`;
    const rows = [
      ['Model', config.opencode?.model || '—'],
      ['API Base URL', config.api?.base_url || '—'],
      ['API Key Env', config.api?.api_key_env || '—'],
      ['Dashboard Port', config.dashboard?.port || '—'],
      ['Max Iterations', config.loop?.max_iterations || '—'],
    ];
    rows.forEach(([k,v]) => { html += `<tr><td>${k}</td><td>${v}</td></tr>`; });
    html += '</tbody></table>';
    document.getElementById('main-content').innerHTML = html;
  });
}

// ── Helpers ───────────────────────────────────────────

function esc(s) {
  if (!s) return '';
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function renderEmptyState(msg) {
  document.getElementById('main-content').innerHTML = `
    <div class="empty-state">
      <div class="icon">◈</div>
      <h2>No Project Found</h2>
      <p>${msg || 'Go to a project directory and run <code>agent-loop -t "description"</code>'}</p>
    </div>`;
}
