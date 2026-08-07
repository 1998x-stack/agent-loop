import type {
  TaskSummary,
  TaskDetail,
  DashboardState,
  Feature,
  TimelineSession,
  Artifacts,
  FileTree,
  ConsoleConfig,
} from '../types';

const BASE = '/api';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`${res.status}: ${err}`);
  }
  return res.json();
}

export const api = {
  // Tasks
  createTask: (name: string) =>
    request<TaskSummary>('/tasks', {
      method: 'POST',
      body: JSON.stringify({ name }),
    }),

  listTasks: () =>
    request<{ tasks: TaskSummary[] }>('/tasks'),

  getTask: (id: string) =>
    request<TaskDetail>(`/tasks/${id}`),

  deleteTask: (id: string) =>
    request<{ deleted: boolean }>(`/tasks/${id}`, { method: 'DELETE' }),

  // Execution
  run: (id: string) =>
    request<{ task_id: string; mode: string; started: boolean }>(`/tasks/${id}/run`, { method: 'POST' }),

  loop: (id: string) =>
    request<{ task_id: string; started: boolean }>(`/tasks/${id}/loop`, { method: 'POST' }),

  autoLoop: (id: string) =>
    request<{ task_id: string; started: boolean }>(`/tasks/${id}/auto-loop`, { method: 'POST' }),

  cancel: (id: string) =>
    request<{ task_id: string; cancelled: boolean }>(`/tasks/${id}/cancel`, { method: 'POST' }),

  // Dashboard
  getState: (id: string) =>
    request<DashboardState>(`/tasks/${id}/state`),

  getFeatures: (id: string) =>
    request<Feature[]>(`/tasks/${id}/features`),

  getTimeline: (id: string) =>
    request<TimelineSession[]>(`/tasks/${id}/timeline`),

  getArtifacts: (id: string) =>
    request<Artifacts>(`/tasks/${id}/artifacts`),

  getFiles: (id: string) =>
    request<FileTree>(`/tasks/${id}/files`),

  getConfig: (id: string) =>
    request<ConsoleConfig>(`/tasks/${id}/config`),

  // Assets
  uploadAsset: async (taskId: string, file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${BASE}/tasks/${taskId}/assets`, {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(`${res.status}: ${err}`);
    }
    return res.json() as Promise<{ filename: string; size: number; path: string }>;
  },

  // Prompts
  getPrompt: (taskId: string, name: string) =>
    request<{ name: string; content: string }>(`/tasks/${taskId}/prompts/${name}`),

  updatePrompt: (taskId: string, name: string, content: string) =>
    request<{ name: string; updated: boolean }>(`/tasks/${taskId}/prompts/${name}`, {
      method: 'PUT',
      body: JSON.stringify({ content }),
    }),
};
