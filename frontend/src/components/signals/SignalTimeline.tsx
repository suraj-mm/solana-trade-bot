"use client";

import { motion } from "framer-motion";
import { CheckCircle2, CircleDashed, CircleDot } from "lucide-react";

interface TimelineEvent {
  state: string;
  time: string;
  status: "COMPLETED" | "CURRENT" | "PENDING" | "INVALIDATED";
}

const timeline: TimelineEvent[] = [
  { state: "Created", time: "18:00:12", status: "COMPLETED" },
  { state: "Validated", time: "18:00:15", status: "COMPLETED" },
  { state: "Triggered", time: "18:02:40", status: "CURRENT" },
  { state: "TP1", time: "--:--:--", status: "PENDING" },
  { state: "Closed", time: "--:--:--", status: "PENDING" },
];

export function SignalTimeline() {
  return (
    <div className="w-full bg-neutral-900 border border-neutral-800 rounded-2xl p-6">
      <h3 className="text-lg font-semibold border-b border-neutral-800 pb-3 mb-6">Signal Lifecycle</h3>
      <div className="relative">
        {/* Connecting Line */}
        <div className="absolute left-3 top-2 bottom-6 w-0.5 bg-neutral-800" />
        
        <div className="space-y-6 relative">
          {timeline.map((item, i) => (
            <motion.div 
              key={item.state}
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.1 }}
              className="flex items-center space-x-4"
            >
              <div className="bg-neutral-900 z-10 relative">
                {item.status === "COMPLETED" && <CheckCircle2 className="w-6 h-6 text-emerald-500 bg-neutral-900 rounded-full" />}
                {item.status === "CURRENT" && (
                  <div className="relative">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                    <CircleDot className="w-6 h-6 text-emerald-400 bg-neutral-900 rounded-full relative z-10" />
                  </div>
                )}
                {item.status === "PENDING" && <CircleDashed className="w-6 h-6 text-neutral-600 bg-neutral-900 rounded-full" />}
                {item.status === "INVALIDATED" && <CheckCircle2 className="w-6 h-6 text-rose-500 bg-neutral-900 rounded-full" />}
              </div>
              <div>
                <p className={`font-semibold ${item.status === 'CURRENT' ? 'text-emerald-400' : item.status === 'COMPLETED' ? 'text-neutral-200' : 'text-neutral-500'}`}>
                  {item.state}
                </p>
                <p className="text-xs text-neutral-500 font-mono mt-0.5">{item.time}</p>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </div>
  );
}
