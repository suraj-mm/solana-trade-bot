"use client";

import { useState } from "react";
import { Settings, ShieldAlert, SlidersHorizontal, Save, KeyRound } from "lucide-react";

export function AdminTerminal() {
  const [killSwitch, setKillSwitch] = useState(false);

  return (
    <div className="w-full bg-neutral-900 border border-neutral-800 rounded-2xl p-6">
      <div className="flex items-center justify-between border-b border-neutral-800 pb-4 mb-6">
        <h3 className="text-lg font-semibold flex items-center space-x-2">
          <Settings className="w-5 h-5 text-emerald-400" />
          <span>Admin Intelligence Panel</span>
        </h3>
        <button className="flex items-center space-x-2 text-xs font-semibold uppercase bg-emerald-500/10 text-emerald-400 px-4 py-2 rounded-lg border border-emerald-500/20 hover:bg-emerald-500/20 transition-colors">
          <Save className="w-4 h-4" />
          <span>Commit Changes</span>
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        {/* Core Controls */}
        <div className="space-y-6 lg:col-span-1">
          {/* Master Kill Switch */}
          <div className="bg-neutral-950 p-5 rounded-xl border border-rose-500/30">
            <div className="flex justify-between items-start mb-4">
              <div>
                <h4 className="font-semibold text-rose-400 flex items-center space-x-2">
                  <ShieldAlert className="w-4 h-4" />
                  <span>Master Kill Switch</span>
                </h4>
                <p className="text-xs text-neutral-500 mt-1">Halt all automated execution.</p>
              </div>
              <button 
                onClick={() => setKillSwitch(!killSwitch)}
                className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${killSwitch ? 'bg-rose-500' : 'bg-neutral-700'}`}
              >
                <span className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${killSwitch ? 'translate-x-6' : 'translate-x-1'}`} />
              </button>
            </div>
            {killSwitch && (
              <div className="text-xs font-mono bg-rose-500/10 text-rose-400 p-2 rounded-md border border-rose-500/20">
                ACTIVE: SYSTEM HALTED
              </div>
            )}
          </div>

          {/* Model Weights */}
          <div className="bg-neutral-950 p-5 rounded-xl border border-neutral-800">
            <h4 className="font-semibold text-neutral-200 flex items-center space-x-2 mb-4">
              <SlidersHorizontal className="w-4 h-4 text-emerald-400" />
              <span>Model Confidence Weights</span>
            </h4>
            <div className="space-y-4">
              <div>
                <div className="flex justify-between text-xs text-neutral-400 mb-1">
                  <span>Price Action Model</span>
                  <span>40%</span>
                </div>
                <div className="h-1.5 bg-neutral-800 rounded-full overflow-hidden">
                  <div className="h-full bg-emerald-500 w-[40%]"></div>
                </div>
              </div>
              <div>
                <div className="flex justify-between text-xs text-neutral-400 mb-1">
                  <span>Orderflow Model</span>
                  <span>40%</span>
                </div>
                <div className="h-1.5 bg-neutral-800 rounded-full overflow-hidden">
                  <div className="h-full bg-emerald-500 w-[40%]"></div>
                </div>
              </div>
              <div>
                <div className="flex justify-between text-xs text-neutral-400 mb-1">
                  <span>Macro Risk Model</span>
                  <span>20%</span>
                </div>
                <div className="h-1.5 bg-neutral-800 rounded-full overflow-hidden">
                  <div className="h-full bg-emerald-500 w-[20%]"></div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Dynamic Thresholds */}
        <div className="space-y-6 lg:col-span-2">
          <div className="bg-neutral-950 p-5 rounded-xl border border-neutral-800 h-full">
            <h4 className="font-semibold text-neutral-200 flex items-center space-x-2 mb-6">
              <KeyRound className="w-4 h-4 text-emerald-400" />
              <span>Execution Thresholds</span>
            </h4>
            
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="space-y-2">
                <label className="text-xs font-medium text-neutral-400 uppercase tracking-wider">Min Expected RR</label>
                <div className="flex bg-neutral-900 border border-neutral-800 rounded-lg overflow-hidden">
                  <input type="number" defaultValue="2.0" className="w-full bg-transparent text-sm px-3 py-2 outline-none text-white font-mono" />
                  <span className="px-3 py-2 bg-neutral-800 text-neutral-400 text-sm font-mono border-l border-neutral-700">R</span>
                </div>
              </div>

              <div className="space-y-2">
                <label className="text-xs font-medium text-neutral-400 uppercase tracking-wider">Min AI Probability</label>
                <div className="flex bg-neutral-900 border border-neutral-800 rounded-lg overflow-hidden">
                  <input type="number" defaultValue="65.0" className="w-full bg-transparent text-sm px-3 py-2 outline-none text-white font-mono" />
                  <span className="px-3 py-2 bg-neutral-800 text-neutral-400 text-sm font-mono border-l border-neutral-700">%</span>
                </div>
              </div>

              <div className="space-y-2">
                <label className="text-xs font-medium text-neutral-400 uppercase tracking-wider">Max Drawdown Kill</label>
                <div className="flex bg-neutral-900 border border-neutral-800 rounded-lg overflow-hidden border-rose-500/30 focus-within:border-rose-500 transition-colors">
                  <input type="number" defaultValue="-5.0" className="w-full bg-transparent text-sm px-3 py-2 outline-none text-white font-mono" />
                  <span className="px-3 py-2 bg-neutral-800 text-neutral-400 text-sm font-mono border-l border-neutral-700">%</span>
                </div>
                <p className="text-[10px] text-neutral-500">Auto-triggers kill switch</p>
              </div>

              <div className="space-y-2">
                <label className="text-xs font-medium text-neutral-400 uppercase tracking-wider">Regime Routing</label>
                <select className="w-full bg-neutral-900 border border-neutral-800 text-sm rounded-lg px-3 py-2 outline-none text-white focus:border-emerald-500 transition-colors">
                  <option>Auto (AI Driven)</option>
                  <option>Force Trend Following</option>
                  <option>Force Mean Reversion</option>
                </select>
              </div>
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
