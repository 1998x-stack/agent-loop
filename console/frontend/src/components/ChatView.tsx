import React, { useState, useRef } from 'react';
import { api } from '../api/client';
import { ErrorBanner } from './ErrorBanner';
import { LoadingSpinner } from './LoadingSpinner';

interface ChatViewProps {
  taskId: string;
  taskName: string;
  onRun: () => void;
  running?: boolean;
  error?: string | null;
  onErrorDismiss?: () => void;
}

export const ChatView: React.FC<ChatViewProps> = ({
  taskId, taskName, onRun, running, error, onErrorDismiss,
}) => {
  const [messages, setMessages] = useState<{ role: string; content: string }[]>([]);
  const [input, setInput] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleSend = () => {
    const text = input.trim();
    if (!text) return;
    setMessages(prev => [...prev, { role: 'user', content: text }]);
    setInput('');
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleSend();
  };

  const handleRunClick = async () => {
    // Save the user's project description before running init
    const description = messages
      .filter(m => m.role === 'user')
      .map(m => m.content)
      .join('\n\n');
    if (description) {
      try {
        await api.updatePrompt(taskId, 'description.md', description);
      } catch {
        // Best-effort: run even if save fails
      }
    }
    onRun();
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      await api.uploadAsset(taskId, file);
      setMessages(prev => [...prev, { role: 'system', content: `File uploaded: ${file.name}` }]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Upload failed';
      setMessages(prev => [...prev, { role: 'system', content: `Upload error: ${msg}` }]);
    }
    // Reset input so the same file can be re-selected
    e.target.value = '';
  };

  return (
    <div className="chat-view">
      <div className="dashboard-toolbar">
        <div className="dashboard-toolbar-left">
          <span className="badge status-chatting">chatting</span>
          <span style={{ fontWeight: 600 }}>{taskName}</span>
        </div>
        <div className="dashboard-toolbar-right">
          <button className="btn btn-primary" onClick={handleRunClick} disabled={running}>
            {running ? '⏳ Starting...' : '▶ Run'}
          </button>
        </div>
      </div>
      {error && onErrorDismiss && (
        <ErrorBanner message={error} onDismiss={onErrorDismiss} />
      )}
      <div className="chat-messages">
        {messages.length === 0 && !running && (
          <div style={{ textAlign: 'center', color: 'var(--text-muted)', marginTop: 40 }}>
            <p>Chatting phase — edit prompts and upload assets before running.</p>
          </div>
        )}
        {running && <LoadingSpinner size="small" />}
        {messages.map((msg, i) => (
          <div key={i} className={`chat-message ${msg.role === 'system' ? 'assistant' : msg.role}`}>
            {msg.content}
          </div>
        ))}
      </div>
      <div className="chat-input-area">
        <input
          className="chat-input"
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder="Type a message..."
          onKeyDown={handleKeyDown}
        />
        <button
          className="btn-icon"
          onClick={() => fileInputRef.current?.click()}
          title="Upload file"
        >
          📎
        </button>
        <input
          ref={fileInputRef}
          type="file"
          style={{ display: 'none' }}
          onChange={handleFileUpload}
        />
        <button className="btn btn-secondary" onClick={handleSend} disabled={!input.trim()}>
          Send
        </button>
      </div>
    </div>
  );
};
