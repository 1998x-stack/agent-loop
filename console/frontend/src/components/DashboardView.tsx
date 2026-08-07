import React, { useState, useCallback, useRef, useImperativeHandle, useEffect } from 'react';
import type { DashboardState, TimelineSession, Artifacts, FileNode, FileTree, SSEEvent } from '../types';
import { api } from '../api/client';
import { ErrorBanner } from './ErrorBanner';
import { LoadingSpinner } from './LoadingSpinner';

// SSE payload type interfaces
interface ProgressPayload { task_id: string; delta: string }
interface LogPayload { task_id: string; line: string; message?: string }

interface DashboardViewProps {
  taskId: string;
  taskName: string;
  state: DashboardState | null;
  onLoop: () => void;
  onAutoLoop: () => void;
  onCancel: () => void;
  error?: string | null;
  loading?: boolean;
  onErrorDismiss?: () => void;
}

export interface DashboardViewHandle {
  onSSEEvent(event: SSEEvent): void;
}

type Panel = 'overview' | 'features' | 'timeline' | 'artifacts' | 'settings' | 'files';

const panels: { id: Panel; label: string; icon: string }[] = [
  { id: 'overview',  label: 'Overview',  icon: '📊' },
  { id: 'features',  label: 'Features',  icon: '🗂️' },
  { id: 'timeline',  label: 'Timeline',  icon: '📜' },
  { id: 'artifacts', label: 'Artifacts', icon: '📄' },
  { id: 'settings',  label: 'Settings',  icon: '🔧' },
  { id: 'files',     label: 'Files',     icon: '⊞' },
];

const LogSection: React.FC<{ lines: string[]; autoExpand?: boolean }> = ({ lines, autoExpand }) => {
  const [expanded, setExpanded] = useState(autoExpand ?? false);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Auto-expand when new log lines arrive and panel was closed
  useEffect(() => {
    if (autoExpand && lines.length > 0 && !expanded) {
      setExpanded(true);
    }
  }, [lines, autoExpand]);

  useEffect(() => {
    if (expanded && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [lines, expanded]);

  return (
    <div style={{ marginTop: 16 }}>
      <div
        style={{ cursor: 'pointer', userSelect: 'none', display: 'flex', alignItems: 'center', gap: 6 }}
        onClick={() => setExpanded(!expanded)}
      >
        <span>{expanded ? '▼' : '▶'}</span>
        <span style={{ fontSize: 13, fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5, color: 'var(--text-muted)' }}>
          Session Log ({lines.length} lines)
        </span>
      </div>
      {expanded && (
        <pre style={{
          maxHeight: 300, overflow: 'auto', fontSize: 11,
          background: 'var(--bg-secondary)', padding: 8, borderRadius: 4,
          marginTop: 6, lineHeight: 1.4,
        }}>
          {lines.length === 0 ? <span style={{ color: 'var(--text-muted)' }}>(no log entries yet)</span> : (
            lines.map((line, i) => <div key={i}>{line}</div>)
          )}
          <div ref={bottomRef} />
        </pre>
      )}
    </div>
  );
};

const OverviewPanel: React.FC<{ state: DashboardState; logLines: string[] }> = ({ state, logLines }) => (
  <div>
    <div className="stats-grid">
      <div className="stat-card">
        <div className="stat-card-label">Project</div>
        <div className="stat-card-value" style={{ fontSize: 18 }}>{state.project}</div>
      </div>
      <div className="stat-card">
        <div className="stat-card-label">Status</div>
        <div className="stat-card-value" style={{ fontSize: 18 }}>
          <span className={`badge status-${state.status}`}>{state.status}</span>
          {state.running && (
            <span style={{ marginLeft: 8, fontSize: 12, color: 'var(--accent)' }}>⏳ working...</span>
          )}
        </div>
      </div>
      <div className="stat-card">
        <div className="stat-card-label">Features</div>
        <div className="stat-card-value">{state.features.passing}/{state.features.total}</div>
      </div>
      <div className="stat-card">
        <div className="stat-card-label">Sessions</div>
        <div className="stat-card-value">{state.session_count}</div>
      </div>
      <div className="stat-card">
        <div className="stat-card-label">Current Feature</div>
        <div className="stat-card-value" style={{ fontSize: 14, fontWeight: 500 }}>
          {state.current_feature || '—'}
        </div>
      </div>
      <div className="stat-card">
        <div className="stat-card-label">Est. Remaining</div>
        <div className="stat-card-value" style={{ fontSize: 18 }}>
          {state.estimated_remaining || '—'}
        </div>
      </div>
    </div>
    {state.features.by_category && Object.keys(state.features.by_category).length > 0 && (
      <div>
        <h3 style={{ fontSize: 13, color: 'var(--text-muted)', marginBottom: 8, textTransform: 'uppercase', letterSpacing: 0.5 }}>
          By Category
        </h3>
        <div className="stats-grid">
          {Object.entries(state.features.by_category).map(([cat, counts]) => (
            <div key={cat} className="stat-card">
              <div className="stat-card-label">{cat}</div>
              <div className="stat-card-value" style={{ fontSize: 16 }}>
                {counts.passing}/{counts.total}
              </div>
            </div>
          ))}
        </div>
      </div>
    )}
    <LogSection lines={logLines} autoExpand={state.running || logLines.length > 0} />
  </div>
);

const FeaturesPanel: React.FC<{ features: DashboardState['features'] }> = ({ features }) => (
  <div>
    {features.list.map(f => (
      <div key={f.id} className="feature-item">
        <span className={f.passes ? 'feature-pass' : 'feature-fail'}>
          {f.passes ? '✓' : '○'}
        </span>
        <span style={{ flex: 1 }}>{f.id}</span>
        <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{f.category}</span>
      </div>
    ))}
  </div>
);

const TimelinePanel: React.FC<{ sessions?: TimelineSession[] }> = ({ sessions }) => {
  if (!sessions || sessions.length === 0) {
    return <div style={{ color: 'var(--text-muted)' }}>No sessions yet.</div>;
  }
  return (
    <div>
      {sessions.map((s, i) => (
        <div key={i} className="timeline-entry">
          <div className="timeline-ts">{s.timestamp}</div>
          <div className="timeline-feature">{s.feature || '—'}</div>
          {s.summary.length > 0 && (
            <div className="timeline-summary">
              {s.summary.map((line, j) => <div key={j}>• {line}</div>)}
            </div>
          )}
        </div>
      ))}
    </div>
  );
};

const ArtifactsPanel: React.FC<{ artifacts?: Artifacts }> = ({ artifacts }) => {
  const [tab, setTab] = useState<'feature_list' | 'progress_log' | 'init_sh'>('feature_list');

  if (!artifacts) {
    return <div style={{ color: 'var(--text-muted)' }}>No artifacts yet.</div>;
  }

  const tabs = [
    { id: 'feature_list' as const, label: 'feature_list.json' },
    { id: 'progress_log' as const, label: '.claude-progress.txt' },
    { id: 'init_sh' as const, label: 'init.sh' },
  ];

  let content = '';
  if (tab === 'feature_list' && artifacts.feature_list) {
    content = JSON.stringify(artifacts.feature_list, null, 2);
  } else if (tab === 'progress_log' && artifacts.progress_log) {
    content = artifacts.progress_log;
  } else if (tab === 'init_sh' && artifacts.init_sh) {
    content = artifacts.init_sh;
  } else {
    content = '(not available)';
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div className="artifact-tabs">
        {tabs.map(t => (
          <button
            key={t.id}
            className={`artifact-tab${tab === t.id ? ' active' : ''}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <pre className="artifact-content">{content}</pre>
    </div>
  );
};

const FileTreeNode: React.FC<{ node: FileNode; depth: number }> = ({ node, depth }) => {
  const [expanded, setExpanded] = useState(true);
  const isDir = node.type === 'dir';

  return (
    <div style={{ marginLeft: depth > 0 ? 16 : 0 }}>
      <div className="file-tree-item" onClick={() => isDir && setExpanded(!expanded)}>
        {isDir && (
          <span className="file-tree-toggle">{expanded ? '▼' : '▶'}</span>
        )}
        {!isDir && <span className="file-tree-toggle" style={{ visibility: 'hidden' }}>▶</span>}
        <span className="file-tree-name" style={{ color: isDir ? 'var(--accent)' : undefined }}>
          {node.name}
        </span>
        {!isDir && node.size !== undefined && (
          <span className="file-size">
            {node.size > 1024 ? `${(node.size / 1024).toFixed(1)} KB` : `${node.size} B`}
          </span>
        )}
      </div>
      {isDir && expanded && node.children && (
        <div>
          {node.children.map((child, i) => (
            <FileTreeNode key={i} node={child} depth={depth + 1} />
          ))}
        </div>
      )}
    </div>
  );
};

const FilesPanel: React.FC<{ fileTree?: { root: FileNode | null } }> = ({ fileTree }) => {
  if (!fileTree || !fileTree.root) {
    return <div style={{ color: 'var(--text-muted)' }}>No files.</div>;
  }
  return <FileTreeNode node={fileTree.root} depth={0} />;
};

const SettingsPanel: React.FC<{ taskId: string }> = ({ taskId }) => (
  <div>
    <div className="setting-row">
      <span className="setting-label">Task ID</span>
      <span className="setting-value">{taskId}</span>
    </div>
    <div className="setting-row">
      <span className="setting-label">Model</span>
      <span className="setting-value">agent-loop/standard</span>
    </div>
    <div className="setting-row">
      <span className="setting-label">Status</span>
      <span className="setting-value">via API</span>
    </div>
  </div>
);

export const DashboardView = React.forwardRef<DashboardViewHandle, DashboardViewProps>(({
  taskId, taskName, state, onLoop, onAutoLoop, onCancel,
  error, loading, onErrorDismiss,
}, ref) => {
  const [activePanel, setActivePanel] = useState<Panel>('overview');
  const [logLines, setLogLines] = useState<string[]>([]);
  const [progressBuffer, setProgressBuffer] = useState<string>('');
  const [timelineSessions, setTimelineSessions] = useState<TimelineSession[]>([]);
  const [fileTree, setFileTree] = useState<FileTree | null>(null);
  const [artifactsData, setArtifactsData] = useState<Artifacts | null>(null);

  // Fetch timeline, files, and artifacts on mount
  useEffect(() => {
    api.getTimeline(taskId).then(setTimelineSessions).catch(() => {});
    api.getFiles(taskId).then(setFileTree).catch(() => {});
    api.getArtifacts(taskId).then(setArtifactsData).catch(() => {});
  }, [taskId]);

  // Expose onSSEEvent handler to parent via ref
  const handleSSEEvent = useCallback((event: SSEEvent) => {
    switch (event.event) {
      case 'progress': {
        const delta = (event.data as unknown as ProgressPayload).delta || '';
        if (delta) setProgressBuffer(prev => prev + delta);
        break;
      }
      case 'log': {
        const line = (event.data as unknown as LogPayload).line || (event.data as unknown as LogPayload).message || '';
        if (line) setLogLines(prev => [...prev, line].slice(-200));
        break;
      }
      case 'file_watch': {
        const data = event.data as unknown as { new?: string[]; modified?: string[]; deleted?: string[] };
        const parts: string[] = [];
        if (data.new && data.new.length > 0) parts.push(`+${data.new.length} new`);
        if (data.modified && data.modified.length > 0) parts.push(`~${data.modified.length} changed`);
        if (data.deleted && data.deleted.length > 0) parts.push(`-${data.deleted.length} deleted`);
        if (parts.length > 0) {
          const summary = `[file_watch] ${parts.join(', ')} — ${[...(data.new || []), ...(data.modified || [])].slice(0, 5).join(', ')}`;
          setLogLines(prev => [...prev, summary].slice(-200));
        }
        break;
      }
    }
  }, []);

  useImperativeHandle(ref, () => ({
    onSSEEvent: handleSSEEvent,
  }), [handleSSEEvent]);

  const canExecute = state && state.status === 'execute';

  const artifacts: Artifacts | undefined = artifactsData
    ? {
        ...artifactsData,
        progress_log: progressBuffer || artifactsData.progress_log,
      }
    : state ? {
        feature_list: state.features.list,
        progress_log: progressBuffer || undefined,
      } : undefined;

  return (
    <div className="dashboard-view">
      <div className="dashboard-toolbar">
        <div className="dashboard-toolbar-left">
          <span className={`badge status-${state?.status || 'chatting'}`}>
            {state?.status || 'loading'}
          </span>
          <span style={{ fontWeight: 600 }}>{taskName}</span>
          {state?.current_feature && (
            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
              → {state.current_feature}
            </span>
          )}
        </div>
        <div className="dashboard-toolbar-right">
          {canExecute && !state?.running && (
            <>
              <button className="btn btn-secondary" onClick={onLoop}>▶ Loop Once</button>
              <button className="btn btn-primary" onClick={onAutoLoop}>⏩ Loop Until Done</button>
            </>
          )}
          {state?.running && (
            <button className="btn btn-secondary" style={{ color: 'var(--danger)' }} onClick={onCancel}>
              ⏹ Cancel
            </button>
          )}
        </div>
      </div>
      {error && onErrorDismiss && (
        <ErrorBanner message={error} onDismiss={onErrorDismiss} />
      )}
      <div className="dashboard-panels">
        <nav className="dashboard-side-nav">
          {panels.map(p => (
            <div
              key={p.id}
              className={`nav-item${activePanel === p.id ? ' active' : ''}`}
              onClick={() => setActivePanel(p.id)}
            >
              <span>{p.icon}</span>
              <span>{p.label}</span>
            </div>
          ))}
        </nav>
        <div className="dashboard-panel-content">
          {loading && !state && <LoadingSpinner />}
          {!loading && !state && (
            <div style={{ color: 'var(--text-muted)', textAlign: 'center', marginTop: 40 }}>
              No data available.
            </div>
          )}
          {activePanel === 'overview' && state && <OverviewPanel state={state} logLines={logLines} />}
          {activePanel === 'features' && state && <FeaturesPanel features={state.features} />}
          {activePanel === 'timeline' && <TimelinePanel sessions={timelineSessions} />}
          {activePanel === 'artifacts' && <ArtifactsPanel artifacts={artifacts} />}
          {activePanel === 'settings' && <SettingsPanel taskId={taskId} />}
          {activePanel === 'files' && <FilesPanel fileTree={fileTree ?? undefined} />}
        </div>
      </div>
    </div>
  );
});
