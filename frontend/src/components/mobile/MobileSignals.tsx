"use client";

import { Bell, Target, ShieldAlert, Activity } from "lucide-react";

export function MobileSignals() {
  return (
    <div className="w-full h-full bg-neutral-950 text-neutral-100 flex flex-col p-4 md:hidden overflow-y-auto">
      {/* Mobile Header */}
      <div className="flex justify-between items-center mb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">SOLUSDT</h1>
          <p className="text-emerald-400 text-xs font-mono">LIVE • Binance</p>
        </div>
        <button className="p-2 bg-neutral-900 border border-neutral-800 rounded-full">
          <Bell className="w-5 h-5 text-neutral-400" />
        </button>
      </div>

      {/* Main Verdict Card */}
      <div className="bg-neutral-900 border border-neutral-800 rounded-2xl p-5 mb-4 relative overflow-hidden shadow-2xl">
        <div className="absolute top-0 left-0 w-1 h-full bg-emerald-500"></div>
        <p className="text-neutral-400 text-[10px] font-semibold uppercase tracking-widest mb-1">Executive Decision</p>
        <p className="text-2xl font-bold text-emerald-400 mb-4">HIGH CONVICTION LONG</p>
        
        <div className="grid grid-cols-2 gap-4">
          <div>
            <p className="text-neutral-500 text-[10px] uppercase tracking-wider mb-1">Win Probability</p>
            <p className="text-xl font-bold">84.7%</p>
          </div>
          <div>
            <p className="text-neutral-500 text-[10px] uppercase tracking-wider mb-1">Expected RR</p>
            <p className="text-xl font-bold">2.8R</p>
          </div>
          <div>
            <p className="text-neutral-500 text-[10px] uppercase tracking-wider mb-1">AI Grade</p>
            <p className="text-xl font-bold text-emerald-400">A+</p>
          </div>
          <div>
            <p className="text-neutral-500 text-[10px] uppercase tracking-wider mb-1">Risk Profile</p>
            <p className="text-xl font-bold flex items-center space-x-1">
              <ShieldAlert className="w-4 h-4 text-amber-400" />
              <span className="text-amber-400 text-sm">Moderate</span>
            </p>
          </div>
        </div>
      </div>

      {/* Intelligence Summary */}
      <div className="bg-neutral-900 border border-neutral-800 rounded-2xl p-5 mb-4">
        <h4 className="text-xs font-semibold text-neutral-400 uppercase tracking-wider mb-3">Intelligence Summary</h4>
        <div className="space-y-3">
          <div className="flex items-start space-x-3 bg-neutral-950 p-3 rounded-xl border border-neutral-800/50">
            <Target className="w-4 h-4 text-emerald-400 mt-0.5" />
            <div>
              <p className="text-sm font-medium">Strong OI Expansion</p>
              <p className="text-[10px] text-neutral-500">+17 AI Weight</p>
            </div>
          </div>
          <div className="flex items-start space-x-3 bg-neutral-950 p-3 rounded-xl border border-neutral-800/50">
            <Activity className="w-4 h-4 text-emerald-400 mt-0.5" />
            <div>
              <p className="text-sm font-medium">Bullish Sweep</p>
              <p className="text-[10px] text-neutral-500">+15 AI Weight</p>
            </div>
          </div>
        </div>
      </div>

      {/* Fast Action */}
      <button className="w-full bg-emerald-500 hover:bg-emerald-600 text-neutral-950 font-bold py-4 rounded-xl mt-auto transition-colors active:scale-95 shadow-lg shadow-emerald-500/20">
        EXECUTE STRATEGY
      </button>
    </div>
  );
}
