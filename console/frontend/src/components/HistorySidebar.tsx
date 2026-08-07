import React from 'react';
import type { TaskSummary } from '../types';

interface HistorySidebarProps {
  tasks: TaskSummary[];
  activeTaskId: string | null;
  collapsed: boolean;
  onSelect: (id: string) => void;
  onToggle: () => void;
}

export const HistorySidebar: React.FC<HistorySidebarProps> = ({
  tasks,
  activeTaskId,
  collapsed,
  onSelect,
  onToggle,
}) => {
  return (
    <aside className={`sidebar${collapsed ? ' collapsed' : ''}`}>
      <div className="sidebar-header">
        <h3>Tasks</h3>
        <button className="sidebar-toggle" onClick={onToggle} title="Toggle sidebar">
          «
        </button>
      </div>
      <div className="sidebar-task-list">
        {tasks.length === 0 && (
          <div style={{ padding: '20px 14px', color: 'var(--text-muted)', fontSize: 12, textAlign: 'center' }}>
            No tasks yet
          </div>
        )}
        {tasks.map(task => (
          <div
            key={task.id}
            className={`sidebar-task-item${task.id === activeTaskId ? ' active' : ''}`}
            onClick={() => onSelect(task.id)}
          >
            <span className="sidebar-task-name" title={task.name}>
              {task.name}
            </span>
            <span className={`sidebar-task-status status-${task.status}`}>
              {task.status}
            </span>
          </div>
        ))}
      </div>
    </aside>
  );
};
