// === Task types ===

export interface TaskSummary {
  id: string;
  name: string;
  status: 'chatting' | 'init' | 'execute' | 'done';
  created_at: string;
  task_dir: string;
}

export interface TaskDetail extends TaskSummary {
  files: string[];
  has_feature_list: boolean;
  has_progress: boolean;
  has_init_sh: boolean;
}

// === Feature types ===

export interface Feature {
  id: string;
  category: string;
  priority: number;
  description: string;
  steps: string[];
  passes: boolean;
}

export interface FeatureCategory {
  total: number;
  passing: number;
}

// === Dashboard types ===

export interface DashboardState {
  project: string;
  running: boolean;
  status: string;
  features: {
    total: number;
    passing: number;
    pending: number;
    list: Feature[];
    by_category: Record<string, FeatureCategory>;
  };
  session_count: number;
  current_feature: string | null;
  estimated_remaining: string | null;
  last_activity: string | null;
}

// === Artifact types ===

export interface Artifacts {
  feature_list?: Feature[];
  progress_log?: string;
  init_sh?: string;
}

// === Timeline types ===

export interface TimelineSession {
  timestamp: string;
  agent: string;
  feature: string;
  summary: string[];
}

// === File tree types ===

export interface FileNode {
  name: string;
  type: 'file' | 'dir';
  size?: number;
  children?: FileNode[];
}

export interface FileTree {
  root: FileNode | null;
}

// === SSE types ===

export type SSEEventType = 'status' | 'progress' | 'feature_update' | 'feature_list' | 'log' | 'error' | 'ping' | 'file_watch';

export interface SSEEvent {
  task_id: string;
  event: SSEEventType;
  data: Record<string, unknown>;
}

// === Config types ===

export interface ConsoleConfig {
  model: string;
  api_base_url: string;
  api_key_env: string;
  port: number;
  task_dir: string;
}
