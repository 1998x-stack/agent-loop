import React, { useState, useCallback, useEffect, useRef } from 'react';
import { Routes, Route, useNavigate, useParams, useLocation } from 'react-router-dom';
import type { SSEEvent, TaskSummary, DashboardState } from './types';
import { useSSE } from './hooks/useSSE';
import { TopBar } from './components/TopBar';
import { HistorySidebar } from './components/HistorySidebar';
import { StatusBar } from './components/StatusBar';
import { EmptyState } from './components/EmptyState';
import { ChatView } from './components/ChatView';
import { DashboardView, type DashboardViewHandle } from './components/DashboardView';
import { CreateTaskModal } from './components/CreateTaskModal';
import { api } from './api/client';

// SSE payload type interfaces
interface StatusPayload { task_id: string; status: string }
interface FeatureUpdatePayload { feature_id: string; passes: boolean }

const TaskRouter: React.FC = () => {
  const { taskId } = useParams<{ taskId: string }>();
  const [task, setTask] = useState<TaskSummary | null>(null);
  const [state, setState] = useState<DashboardState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chatRunning, setChatRunning] = useState(false);
  const navigate = useNavigate();
  const dashboardRef = useRef<DashboardViewHandle>(null);

  useEffect(() => {
    if (!taskId) return;
    setError(null);
    api.getTask(taskId).then(t => {
      setTask(t);
      if (t.status !== 'chatting') {
        api.getState(taskId).then(setState).catch(e => {
          setError(e instanceof Error ? e.message : 'Failed to load state');
        });
      }
    }).catch(e => {
      setError(e instanceof Error ? e.message : 'Failed to load task');
      navigate('/');
    });
  }, [taskId]);

  const handleSSEEvent = useCallback((event: SSEEvent) => {
    if (event.task_id !== taskId) return;
    if (event.event === 'status') {
      const { status: newStatus } = event.data as unknown as StatusPayload;
      setState((prev: DashboardState | null) => prev ? { ...prev, status: newStatus, running: newStatus === 'init' } : prev);
      setTask(prev => prev ? { ...prev, status: newStatus as TaskSummary['status'] } : prev);
    }
    if (event.event === 'feature_update') {
      const { feature_id, passes } = event.data as unknown as FeatureUpdatePayload;
      setState((prev: DashboardState | null) => {
        if (!prev) return prev;
        const list = prev.features.list.map(f =>
          f.id === feature_id ? { ...f, passes: !!passes } : f
        );
        return { ...prev, features: { ...prev.features, list, passing: list.filter(f => f.passes).length } };
      });
    }
    // Forward to DashboardView for local state (progress, log)
    dashboardRef.current?.onSSEEvent(event);
  }, [taskId]);

  useSSE(handleSSEEvent);

  if (!task) return null;

  const handleRun = async () => {
    setChatRunning(true);
    setError(null);
    try {
      const result = await api.run(taskId!);
      if (result.started) {
        setState((prev: DashboardState | null) => prev ? { ...prev, running: true } : prev);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Run failed');
    } finally {
      setChatRunning(false);
    }
  };

  const handleLoop = async () => {
    setError(null);
    try {
      await api.loop(taskId!);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Loop failed');
    }
  };

  const handleAutoLoop = async () => {
    setError(null);
    try {
      await api.autoLoop(taskId!);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Auto-loop failed');
    }
  };

  const handleCancel = async () => {
    setError(null);
    try {
      await api.cancel(taskId!);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Cancel failed');
    }
  };

  if (task.status === 'chatting') {
    return (
      <ChatView
        taskId={task.id}
        taskName={task.name}
        onRun={handleRun}
        running={chatRunning}
        error={error}
        onErrorDismiss={() => setError(null)}
      />
    );
  }

  return (
    <DashboardView
      ref={dashboardRef}
      taskId={task.id}
      taskName={task.name}
      state={state}
      onLoop={handleLoop}
      onAutoLoop={handleAutoLoop}
      onCancel={handleCancel}
      error={error}
      loading={!state}
      onErrorDismiss={() => setError(null)}
    />
  );
};

const App: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [tasks, setTasks] = useState<TaskSummary[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [connectionState, setConnectionState] = useState<'connecting' | 'open' | 'closed'>('closed');
  const [createError, setCreateError] = useState<string | null>(null);

  const activeTaskId = location.pathname.startsWith('/task/')
    ? location.pathname.split('/')[2] ?? null
    : null;

  const refreshTasks = useCallback(() => {
    api.listTasks().then(r => setTasks(r.tasks)).catch(() => {});
  }, []);

  useEffect(() => {
    refreshTasks();
  }, [refreshTasks]);

  const handleSSEEvent = useCallback((event: SSEEvent) => {
    if (event.event === 'status' || event.event === 'feature_update' || event.event === 'file_watch') {
      refreshTasks();
    }
  }, [refreshTasks]);

  const sse = useSSE(handleSSEEvent);
  useEffect(() => { setConnectionState(sse.connectionState); }, [sse.connectionState]);

  const handleCreateTask = async (name: string) => {
    setCreateError(null);
    try {
      const task = await api.createTask(name);
      setShowCreate(false);
      navigate(`/task/${task.id}`);
      refreshTasks();
    } catch (e) {
      setCreateError(e instanceof Error ? e.message : 'Create failed');
    }
  };

  return (
    <div className="app-layout">
      <TopBar
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
        onNewTask={() => setShowCreate(true)}
      />
      <div className="app-body">
        <HistorySidebar
          tasks={tasks}
          activeTaskId={activeTaskId}
          collapsed={!sidebarOpen}
          onSelect={(id) => navigate(`/task/${id}`)}
          onToggle={() => setSidebarOpen(!sidebarOpen)}
        />
        <main className="main-content">
          <Routes>
            <Route path="/" element={<EmptyState onCreateTask={() => setShowCreate(true)} />} />
            <Route path="/task/:taskId" element={<TaskRouter />} />
          </Routes>
        </main>
      </div>
      <StatusBar connectionState={connectionState} />
      <CreateTaskModal
        open={showCreate}
        onClose={() => { setShowCreate(false); setCreateError(null); }}
        onCreate={handleCreateTask}
        error={createError}
        onErrorDismiss={() => setCreateError(null)}
      />
    </div>
  );
};

export default App;
