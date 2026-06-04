"use client";

import { useState } from 'react';
import { useTradeHistory } from '@/hooks/queries';

export function TradeHistory() {
  const { data: history, isLoading } = useTradeHistory();
  const [filter, setFilter] = useState('ALL');

  if (isLoading) return <div className="text-neutral-500 font-mono text-sm">Loading history...</div>;

  const filteredHistory = history?.filter((t: any) => filter === 'ALL' || t.decision === filter) || [];

  return (
    <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl p-6">
      <div className="flex justify-between items-center mb-6">
        <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest">Permanent Trade Archive</p>
        <div className="flex gap-2">
          {['ALL', 'LONG', 'SHORT'].map(f => (
            <button 
              key={f}
              onClick={() => setFilter(f)}
              className={`px-3 py-1 text-[10px] uppercase font-mono rounded border ${filter === f ? 'bg-neutral-800 border-neutral-600 text-white' : 'bg-transparent border-neutral-800 text-neutral-500'}`}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left font-mono text-sm text-neutral-400">
          <thead>
            <tr className="border-b border-neutral-800 text-[10px] uppercase tracking-widest text-neutral-600">
              <th className="pb-3 font-normal">Date</th>
              <th className="pb-3 font-normal">Direction</th>
              <th className="pb-3 font-normal">Entry</th>
              <th className="pb-3 font-normal">SL</th>
              <th className="pb-3 font-normal">TP</th>
              <th className="pb-3 font-normal">Outcome</th>
              <th className="pb-3 font-normal">RR</th>
              <th className="pb-3 font-normal">Confidence</th>
              <th className="pb-3 font-normal text-right">Grade</th>
            </tr>
          </thead>
          <tbody>
            {filteredHistory.map((trade: any) => (
              <tr key={trade.id} className="border-b border-neutral-900 last:border-0 hover:bg-neutral-900/50">
                <td className="py-4 text-neutral-500">{new Date(trade.created_at).toLocaleDateString()}</td>
                <td className={`py-4 ${trade.decision === 'LONG' ? 'text-emerald-400' : 'text-rose-400'}`}>{trade.decision}</td>
                <td className="py-4 text-white">{trade.entry_price}</td>
                <td className="py-4 text-rose-500/70">{trade.stop_loss}</td>
                <td className="py-4 text-emerald-500/70">{trade.target}</td>
                <td className="py-4">{trade.status}</td>
                <td className="py-4 text-neutral-300">{trade.rr_achieved || '--'}</td>
                <td className="py-4">{trade.confidence}%</td>
                <td className="py-4 text-right text-emerald-400">{trade.grade}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
