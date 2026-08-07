import React, { useState } from 'react';
import { ErrorBanner } from './ErrorBanner';

interface CreateTaskModalProps {
  open: boolean;
  onClose: () => void;
  onCreate: (name: string) => void;
  error?: string | null;
  onErrorDismiss?: () => void;
}

export const CreateTaskModal: React.FC<CreateTaskModalProps> = ({ open, onClose, onCreate, error, onErrorDismiss }) => {
  const [name, setName] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = () => {
    setValidationError(null);
    const trimmed = name.trim();
    if (!trimmed) return;
    if (!/^[a-zA-Z0-9_\-.]+$/.test(trimmed)) {
      setValidationError('Name can only contain letters, digits, hyphens, underscores, and dots');
      return;
    }
    onCreate(trimmed);
    setName('');
  };

  return (
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: 'rgba(0,0,0,0.6)',
      }}
      onClick={onClose}
    >
      <div
        style={{
          background: 'var(--bg-secondary)',
          border: '1px solid var(--border-color)',
          borderRadius: 'var(--radius-lg)',
          padding: 24,
          width: 360,
        }}
        onClick={e => e.stopPropagation()}
      >
        <h3 style={{ marginBottom: 16, fontSize: 16 }}>New Task</h3>
        {error && onErrorDismiss && (
          <div style={{ marginBottom: 12 }}>
            <ErrorBanner message={error} onDismiss={onErrorDismiss} />
          </div>
        )}
        {validationError && (
          <div style={{ marginBottom: 12, color: 'var(--danger)', fontSize: 13, padding: '6px 10px', background: 'rgba(255,0,0,0.08)', borderRadius: 4 }}>
            {validationError}
          </div>
        )}
        <input
          className="chat-input"
          value={name}
          onChange={e => { setName(e.target.value); setValidationError(null); }}
          placeholder="Task name (e.g., my-app)"
          autoFocus
          style={{ width: '100%', marginBottom: 16 }}
          onKeyDown={e => { if (e.key === 'Enter') handleSubmit(); }}
        />
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <button className="btn btn-secondary" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={handleSubmit} disabled={!name.trim()}>
            Create
          </button>
        </div>
      </div>
    </div>
  );
};
