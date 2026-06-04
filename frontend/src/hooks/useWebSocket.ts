import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';

const getWsUrl = () => {
  if (typeof window === "undefined") return "ws://localhost:8000/ws/live";
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/live`;
};
const WS_URL = getWsUrl();

export const useLiveWebSocket = () => {
  const queryClient = useQueryClient();
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const connect = () => {
      const ws = new WebSocket(WS_URL);

      ws.onopen = () => {
        console.log("WebSocket Connected to BEYORA Intelligence Stream");
      };

      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          
          // The backend sends updates with a 'type' specifying which query to invalidate/update
          // Example: { type: "CURRENT_SIGNAL_UPDATE", data: { ... } }
          
          switch(payload.type) {
             case "CURRENT_SIGNAL_UPDATE":
                queryClient.setQueryData(['currentSignal'], payload.data);
                break;
             case "MARKET_BATTLE_UPDATE":
                queryClient.setQueryData(['marketBattle'], payload.data);
                break;
             case "SIGNAL_LIFECYCLE_UPDATE":
                queryClient.setQueryData(['signalLifecycle'], payload.data);
                break;
             case "NEW_ALERT":
                window.dispatchEvent(new CustomEvent('beyora_alert', { detail: payload.data }));
                break;
             // Add more cases as the backend broadcasts them
             default:
                // Global refetch if unknown type
                queryClient.invalidateQueries();
          }
        } catch (err) {
          console.error("Failed to parse WS message", err);
        }
      };

      ws.onclose = () => {
        console.warn("WebSocket Disconnected. Reconnecting in 5s...");
        setTimeout(connect, 5000);
      };

      wsRef.current = ws;
    };

    connect();

    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [queryClient]);
};
