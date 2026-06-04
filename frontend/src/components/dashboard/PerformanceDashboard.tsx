"use client";

import { Activity, Target, TrendingUp, ShieldAlert, BarChart3 } from "lucide-react";

export function PerformanceDashboard() {
  return (
    <div className="w-full bg-neutral-900 border border-neutral-800 rounded-2xl p-6">
      <div className="flex items-center justify-between border-b border-neutral-800 pb-4 mb-6">
        <h3 className="text-lg font-semibold flex items-center space-x-2">
          <BarChart3 className="w-5 h-5 text-emerald-400" />
          <span>Performance Analytics</span>
        </h3>
        <select className="bg-neutral-950 border border-neutral-800 text-sm rounded-lg px-3 py-1.5 outline-none focus:border-emerald-500 transition-colors">
          <option>All Regimes</option>
          <option>Trending Bullish</option>
          <option>Trending Bearish</option>
          <option>Ranging</option>
        </select>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
        <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800/50">
          <div className="flex items-center space-x-2 text-neutral-400 mb-2">
            <Target className="w-4 h-4" />
            <span className="text-xs font-semibold uppercase">Win Rate</span>
          </div>
          <p className="text-2xl font-bold text-emerald-400">68.4%</p>
        </div>
        
        <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800/50">
          <div className="flex items-center space-x-2 text-neutral-400 mb-2">
            <TrendingUp className="w-4 h-4" />
            <span className="text-xs font-semibold uppercase">Expectancy</span>
          </div>
          <p className="text-2xl font-bold">+1.84R</p>
        </div>

        <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800/50">
          <div className="flex items-center space-x-2 text-neutral-400 mb-2">
            <Activity className="w-4 h-4" />
            <span className="text-xs font-semibold uppercase">Sharpe Ratio</span>
          </div>
          <p className="text-2xl font-bold">2.14</p>
        </div>

        <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800/50">
          <div className="flex items-center space-x-2 text-neutral-400 mb-2">
            <ShieldAlert className="w-4 h-4" />
            <span className="text-xs font-semibold uppercase">Max Drawdown</span>
          </div>
          <p className="text-2xl font-bold text-rose-400">-4.2%</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div>
          <h4 className="text-sm font-medium text-neutral-400 uppercase tracking-wider mb-3">By Session</h4>
          <div className="space-y-2">
            {['London', 'New York', 'Asia'].map(session => (
              <div key={session} className="flex justify-between items-center text-sm bg-neutral-950 px-4 py-2 rounded-lg border border-neutral-800/50">
                <span className="font-medium text-neutral-300">{session}</span>
                <span className="text-emerald-400 font-mono">{session === 'New York' ? '74%' : '62%'}</span>
              </div>
            ))}
          </div>
        </div>
        <div>
          <h4 className="text-sm font-medium text-neutral-400 uppercase tracking-wider mb-3">By AI Grade</h4>
          <div className="space-y-2">
            {['A+', 'A', 'B'].map(grade => (
              <div key={grade} className="flex justify-between items-center text-sm bg-neutral-950 px-4 py-2 rounded-lg border border-neutral-800/50">
                <span className="font-medium text-neutral-300">Grade {grade}</span>
                <span className="text-emerald-400 font-mono">{grade === 'A+' ? '+4.2R' : '+1.1R'}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
