import React from 'react';

interface TopBarProps {
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
  onNewTask: () => void;
  taskName?: string;
}

export const TopBar: React.FC<TopBarProps> = ({ sidebarOpen, onToggleSidebar, onNewTask, taskName }) => {
  return (
    <header className="topbar">
      <div className="topbar-left">
        <button className="btn-icon" onClick={onToggleSidebar} title={sidebarOpen ? 'Close sidebar' : 'Open sidebar'}>
          {sidebarOpen ? '✕' : '☰'}
        </button>
        <div className="topbar-logo">
          Agent <span>Loop</span> Console
        </div>
        {taskName && (
          <span style={{ color: 'var(--text-secondary)', fontSize: 13, marginLeft: 8 }}>
            / {taskName}
          </span>
        )}
      </div>
      <div className="topbar-right">
        <button className="btn btn-primary" onClick={onNewTask}>
          + New Task
        </button>
      </div>
    </header>
  );
};
