import { useEffect, useRef, useState } from 'react';
import type { SSEEvent, SSEEventType } from '../types';

type EventHandler = (event: SSEEvent) => void;

interface UseSSEReturn {
  connectionState: 'connecting' | 'open' | 'closed';
}

const EVENT_TYPES: SSEEventType[] = [
  'status',
  'progress',
  'feature_update',
  'feature_list',
  'log',
  'error',
  'ping',
  'file_watch',
];

export function useSSE(onEvent: EventHandler): UseSSEReturn {
  const [connectionState, setConnectionState] = useState<'connecting' | 'open' | 'closed'>('closed');
  const onEventRef = useRef<EventHandler>(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    const es = new EventSource('/api/events');
    setConnectionState('connecting');

    es.onopen = () => setConnectionState('open');

    // Handle named SSE events (status, progress, log, etc.)
    for (const eventType of EVENT_TYPES) {
      es.addEventListener(eventType, (msg: MessageEvent) => {
        try {
          const event: SSEEvent = JSON.parse(msg.data);
          onEventRef.current(event);
        } catch {
          // ignore parse errors
        }
      });
    }

    // Fallback for unnamed events
    es.onmessage = (msg) => {
      try {
        const event: SSEEvent = JSON.parse(msg.data);
        onEventRef.current(event);
      } catch {
        // ignore parse errors
      }
    };

    es.onerror = () => {
      setConnectionState('closed');
      // EventSource auto-reconnects; no action needed
    };

    return () => {
      es.close();
    };
  }, []);

  return { connectionState };
}
