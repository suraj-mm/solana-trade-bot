"use client";

import { useState, useEffect } from 'react';

export interface Alert {
  id: string;
  alert_type: string;
  severity: 'INFO' | 'WARNING' | 'HIGH' | 'CRITICAL';
  title: string;
  message: string;
  created_at: string;
}

export function AlertCenter() {
  const [alerts, setAlerts] = useState<Alert[]>([]);

  useEffect(() => {
    // Listen for custom event emitted by the global WebSocket hook
    const handleNewAlert = (e: CustomEvent<Alert>) => {
      setAlerts(prev => [e.detail, ...prev].slice(0, 50)); // Keep last 50
    };

    window.addEventListener('beyora_alert', handleNewAlert as EventListener);
    return () => window.removeEventListener('beyora_alert', handleNewAlert as EventListener);
  }, []);

  const getSeverityColor = (sev: string) => {
    switch(sev) {
      case 'CRITICAL': return 'bg-rose-500 border-rose-500 text-rose-500';
      case 'HIGH': return 'bg-orange-500 border-orange-500 text-orange-500';
      case 'WARNING': return 'bg-yellow-500 border-yellow-500 text-yellow-500';
      default: return 'bg-blue-500 border-blue-500 text-blue-500';
    }
  };

  return (
    <div className="w-80 bg-neutral-950 border-l border-neutral-800/60 h-screen overflow-y-auto flex flex-col hidden xl:flex absolute right-0 top-0">
      <div className="p-6 border-b border-neutral-900 sticky top-0 bg-neutral-950 z-10">
        <h3 className="text-xs font-mono uppercase tracking-widest text-neutral-500 flex items-center justify-between">
          <span>Alert Center</span>
          <span className="bg-rose-900/30 text-rose-400 px-2 py-0.5 rounded text-[10px]">{alerts.length}</span>
        </h3>
      </div>
      
      <div className="p-4 space-y-4">
        {alerts.length === 0 ? (
          <p className="text-xs font-mono text-neutral-600 text-center mt-10">No active alerts</p>
        ) : (
          alerts.map(alert => {
            const colorClass = getSeverityColor(alert.severity);
            return (
              <div key={alert.id} className="bg-neutral-900 border border-neutral-800 rounded p-4 relative overflow-hidden group">
                <div className={`absolute left-0 top-0 bottom-0 w-1 ${colorClass.split(' ')[0]}`}></div>
                <div className="flex justify-between items-start mb-2 pl-2">
                   <span className={`text-[9px] uppercase tracking-widest font-mono ${colorClass.split(' ')[2]}`}>
                     {alert.severity}
                   </span>
                   <span className="text-[9px] text-neutral-600 font-mono">
                     {new Date(alert.created_at).toLocaleTimeString()}
                   </span>
                </div>
                <p className="text-sm text-neutral-200 font-medium mb-1 pl-2">{alert.title}</p>
                <p className="text-xs text-neutral-400 font-mono pl-2 leading-relaxed">{alert.message}</p>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
