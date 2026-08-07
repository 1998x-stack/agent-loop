import React from 'react';

interface StatusBarProps {
  connectionState: 'connecting' | 'open' | 'closed';
  taskId?: string | null;
  taskStatus?: string | null;
}

export const StatusBar: React.FC<StatusBarProps> = ({ connectionState, taskStatus }) => {
  return (
    <footer className="statusbar">
      <span>agent-loop-console</span>
      <div className="statusbar-right">
        {taskStatus && (
          <span>
            Status:{' '}
            <span className={`badge status-${taskStatus}`}>
              {taskStatus}
            </span>
          </span>
        )}
        <span>
          <span className={`connection-dot ${connectionState}`} />{' '}
          {connectionState === 'open' ? 'Connected' : connectionState === 'connecting' ? 'Connecting...' : 'Disconnected'}
        </span>
      </div>
    </footer>
  );
};
