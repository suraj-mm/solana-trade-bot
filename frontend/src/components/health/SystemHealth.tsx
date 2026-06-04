"use client";

import { Activity, Database, Cpu, Globe, Server, AlertTriangle, CheckCircle2 } from "lucide-react";

export function SystemHealth() {
  const metrics = [
    { name: 'WebSocket Feed', status: 'Healthy', latency: '12ms', icon: Globe },
    { name: 'Market Intelligence Engine', status: 'Healthy', latency: '45ms', icon: Cpu },
    { name: 'PostgreSQL DB', status: 'Healthy', latency: '2ms', icon: Database },
    { name: 'AI Ranking Server', status: 'Warning', latency: '240ms', icon: Server },
    { name: 'Execution API', status: 'Healthy', latency: '8ms', icon: Activity }
  ];

  return (
    <div className="w-full bg-neutral-900 border border-neutral-800 rounded-2xl p-6">
      <div className="flex items-center justify-between border-b border-neutral-800 pb-4 mb-6">
        <h3 className="text-lg font-semibold flex items-center space-x-2">
          <Activity className="w-5 h-5 text-emerald-400" />
          <span>System Health</span>
        </h3>
        <div className="flex items-center space-x-2 bg-emerald-500/10 text-emerald-400 px-3 py-1 rounded-full text-xs font-semibold border border-emerald-500/20">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
          <span>ALL SYSTEMS NOMINAL</span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {metrics.map(metric => (
          <div key={metric.name} className="bg-neutral-950 p-4 rounded-xl border border-neutral-800/50 flex flex-col justify-between">
            <div className="flex justify-between items-start mb-4">
              <div className="flex items-center space-x-3">
                <metric.icon className="w-5 h-5 text-neutral-400" />
                <span className="font-medium text-sm text-neutral-200">{metric.name}</span>
              </div>
              {metric.status === 'Healthy' ? (
                <CheckCircle2 className="w-5 h-5 text-emerald-400" />
              ) : (
                <AlertTriangle className="w-5 h-5 text-amber-400 animate-pulse" />
              )}
            </div>
            
            <div className="flex justify-between items-end">
              <div>
                <p className="text-xs text-neutral-500 uppercase tracking-wider mb-1">Status</p>
                <p className={`text-sm font-semibold ${metric.status === 'Healthy' ? 'text-emerald-400' : 'text-amber-400'}`}>
                  {metric.status}
                </p>
              </div>
              <div className="text-right">
                <p className="text-xs text-neutral-500 uppercase tracking-wider mb-1">Latency</p>
                <p className="text-sm font-mono text-neutral-300">{metric.latency}</p>
              </div>
            </div>
          </div>
        ))}

        {/* Global Uptime Metric */}
        <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800 flex flex-col justify-center items-center text-center">
          <p className="text-neutral-500 text-xs font-semibold uppercase mb-2">Global Uptime</p>
          <p className="text-3xl font-bold text-emerald-400 font-mono">99.99%</p>
          <p className="text-xs text-neutral-600 mt-2">Last downtime: 42 days ago</p>
        </div>
      </div>
    </div>
  );
}
