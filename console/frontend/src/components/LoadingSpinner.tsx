import React from 'react';

interface LoadingSpinnerProps {
  size?: 'small' | 'medium';
}

export const LoadingSpinner: React.FC<LoadingSpinnerProps> = ({ size = 'medium' }) => {
  const dimension = size === 'small' ? 20 : 36;
  const borderWidth = size === 'small' ? 2 : 3;

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: size === 'small' ? '12px' : '40px',
      }}
    >
      <div
        style={{
          width: dimension,
          height: dimension,
          border: `${borderWidth}px solid var(--border-color)`,
          borderTopColor: 'var(--accent)',
          borderRadius: '50%',
          animation: 'lc-spin 0.8s linear infinite',
        }}
      />
      <style>{`@keyframes lc-spin { to { transform: rotate(360deg); } }`}</style>
    </div>
  );
};
