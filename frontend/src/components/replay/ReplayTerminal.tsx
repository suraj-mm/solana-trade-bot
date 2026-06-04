"use client";

import { useState } from "react";
import { Play, Pause, StepForward, Rewind, Clock } from "lucide-react";
import { motion } from "framer-motion";

export function ReplayTerminal() {
  const [isPlaying, setIsPlaying] = useState(false);
  const [progress, setProgress] = useState(30);

  return (
    <div className="w-full bg-neutral-900 border border-neutral-800 rounded-2xl p-6">
      <div className="flex items-center justify-between border-b border-neutral-800 pb-4 mb-6">
        <h3 className="text-lg font-semibold flex items-center space-x-2">
          <Clock className="w-5 h-5 text-emerald-400" />
          <span>Trade Replay Engine</span>
        </h3>
        <div className="text-xs font-mono text-neutral-400 bg-neutral-950 px-3 py-1 rounded-md border border-neutral-800">
          ID: SIG_8923_SOL
        </div>
      </div>

      <div className="space-y-6">
        {/* Replay Visualization Area */}
        <div className="h-48 bg-neutral-950 rounded-xl border border-neutral-800 flex items-center justify-center relative overflow-hidden">
          <div className="absolute inset-0 opacity-20">
            {/* Mock chart grid lines */}
            <div className="w-full h-full bg-[linear-gradient(to_right,#80808012_1px,transparent_1px),linear-gradient(to_bottom,#80808012_1px,transparent_1px)] bg-[size:24px_24px]"></div>
          </div>
          
          <div className="z-10 text-center">
            <p className="text-emerald-400 font-mono text-sm mb-2">Replaying Structure...</p>
            <p className="text-neutral-500 text-xs">Simulating market environment at 2026-05-29 14:32 UTC</p>
          </div>
        </div>

        {/* Timeline Progress */}
        <div className="space-y-2">
          <div className="flex justify-between text-xs text-neutral-500 font-mono">
            <span>-15m</span>
            <span>Trigger</span>
            <span>+30m</span>
          </div>
          <div className="h-2 w-full bg-neutral-950 rounded-full overflow-hidden border border-neutral-800">
            <motion.div 
              className="h-full bg-emerald-500"
              initial={{ width: "0%" }}
              animate={{ width: `${progress}%` }}
              transition={{ duration: 0.5 }}
            />
          </div>
        </div>

        {/* Controls */}
        <div className="flex justify-between items-center bg-neutral-950 p-4 rounded-xl border border-neutral-800">
          <div className="flex space-x-4">
            <button className="p-2 text-neutral-400 hover:text-white hover:bg-neutral-800 rounded-lg transition-colors">
              <Rewind className="w-5 h-5" />
            </button>
            <button 
              onClick={() => setIsPlaying(!isPlaying)}
              className="p-2 bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20 rounded-lg transition-colors"
            >
              {isPlaying ? <Pause className="w-5 h-5" /> : <Play className="w-5 h-5" />}
            </button>
            <button className="p-2 text-neutral-400 hover:text-white hover:bg-neutral-800 rounded-lg transition-colors">
              <StepForward className="w-5 h-5" />
            </button>
          </div>
          
          <div className="flex space-x-2">
            {['1x', '2x', '5x'].map(speed => (
              <button 
                key={speed}
                className={`px-3 py-1 text-xs font-mono rounded-md ${speed === '1x' ? 'bg-neutral-800 text-white' : 'text-neutral-500 hover:text-neutral-300'}`}
              >
                {speed}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
