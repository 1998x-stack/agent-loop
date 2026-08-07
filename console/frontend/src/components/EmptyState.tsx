import React from 'react';

interface EmptyStateProps {
  onCreateTask: () => void;
}

export const EmptyState: React.FC<EmptyStateProps> = ({ onCreateTask }) => {
  return (
    <div className="empty-state">
      <div className="empty-state-icon">⚡</div>
      <h2>Agent Loop Console</h2>
      <p>
        Web dashboard for coding tasks powered by AI agents.
        Create a task, upload assets, and let the loop handle the rest.
      </p>
      <button className="btn btn-primary" onClick={onCreateTask}>
        + Create Your First Task
      </button>
    </div>
  );
};
