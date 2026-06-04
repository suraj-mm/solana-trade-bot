"use client";

import { 
  useCurrentSignal, 
  useSignalExecution, 
  useSignalReasoning, 
  useMarketBattle, 
  useMarketState, 
  useAiConfidence, 
  useSignalLifecycle,
  useSystemHealth,
  useActiveTrade,
  useTradeHistory,
  useEnterTradeMutation,
  useSkipTradeMutation,
  useCloseTradeMutation
} from "@/hooks/queries";
import { useLiveWebSocket } from "@/hooks/useWebSocket";
import { AlertCenter } from "@/components/alerts/AlertCenter";
import { ExecutionIntelligencePanel } from "@/components/timeframe/ExecutionIntelligencePanel";

export default function ExecutiveDashboard() {
  // Initialize WebSocket connection (will silently fail and log if Redis is off)
  useLiveWebSocket();

  // Fetch all data from strictly typed React Query hooks mapping to backend
  const { data: signal, isLoading: sigLoading, isError: sigError } = useCurrentSignal();
  const { data: execution } = useSignalExecution();
  const { data: reasoning } = useSignalReasoning();
  const { data: battle } = useMarketBattle();
  const { data: state } = useMarketState();
  const { data: ai } = useAiConfidence();
  const { data: lifecycle } = useSignalLifecycle();
  const { data: health, isError: healthError } = useSystemHealth();

  const { data: activeTrade } = useActiveTrade();
  const { data: tradeHistory } = useTradeHistory();

  const enterTrade = useEnterTradeMutation();
  const skipTrade = useSkipTradeMutation();
  const closeTrade = useCloseTradeMutation();

  // STALENESS & OFFLINE SAFETY BOUNDARIES
  if (healthError || sigError) {
    return (
      <div className="min-h-screen bg-black flex flex-col items-center justify-center space-y-4">
         <h1 className="text-4xl font-mono text-rose-500 uppercase tracking-widest animate-pulse">System Offline</h1>
         <p className="text-neutral-500 font-mono text-sm">Cannot connect to Intelligence API layer.</p>
      </div>
    );
  }

  if (sigLoading || !signal) {
    return (
      <div className="min-h-screen bg-black flex items-center justify-center">
         <div className="w-8 h-8 rounded-full border-2 border-neutral-700 border-t-white animate-spin"></div>
      </div>
    );
  }

  // Derive staleness based on signal age or health latency.
  const isCriticalStale = signal.signal_age > 30;

  const handleEnterTrade = () => {
      enterTrade.mutate({
          price: execution?.current_price ?? 145.0,
          target: execution?.tp1 ?? 147.0,
          stop: execution?.stop_loss ?? 143.0,
          decision: signal.decision
      });
  };

  return (
    <div className="min-h-screen bg-black text-neutral-200 p-8 font-sans selection:bg-neutral-800">
      
      {isCriticalStale && (
        <div className="mb-8 w-full bg-neutral-900 border border-rose-900/50 rounded-lg p-6 text-center">
          <h2 className="text-2xl font-mono text-rose-500 mb-2 tracking-widest uppercase animate-pulse">System Stale</h2>
          <p className="text-neutral-500 font-mono text-sm uppercase">DO NOT TRADE. Latency: {signal.signal_age}s. Automated execution locked.</p>
        </div>
      )}

      <div className={`max-w-7xl mx-auto space-y-10 ${isCriticalStale ? 'opacity-50 pointer-events-none grayscale' : ''}`}>
      
        {/* Header */}
        <header className="flex justify-between items-end border-b border-neutral-900 pb-6">
          <div>
            <div className="flex items-center space-x-4 mb-2">
              <h1 className="text-2xl font-mono tracking-widest uppercase text-white">BEYORA</h1>
              <span className="text-neutral-700">|</span>
              <span className="text-neutral-500 font-mono text-sm tracking-widest uppercase">Intelligence OS</span>
            </div>
            <h2 className="text-5xl font-medium tracking-tight text-neutral-100">Executive Dashboard</h2>
          </div>
          <div className="text-right flex items-center space-x-6">
             <div className="text-left">
                <p className="text-neutral-600 text-[10px] uppercase tracking-widest font-mono mb-1">Target Asset</p>
                <p className="text-xl font-mono text-neutral-300 tracking-wider">{signal.symbol}</p>
             </div>
             <div className="h-8 w-px bg-neutral-800"></div>
            <div className="inline-flex items-center space-x-3 bg-neutral-900 text-neutral-400 px-4 py-2 rounded border border-neutral-800">
              <span className="relative flex h-1.5 w-1.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-emerald-400"></span>
              </span>
              <span className="text-xs uppercase tracking-widest font-mono">Live Sync</span>
            </div>
          </div>
        </header>

        {/* DECISION TERMINAL */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
          {activeTrade ? (
             <div className="col-span-2 bg-gradient-to-br from-emerald-900/20 to-black border border-emerald-900/60 rounded-xl p-8 flex flex-col justify-between">
                <div>
                   <div className="flex items-center justify-between mb-4">
                       <p className="text-emerald-500 text-xs font-mono uppercase tracking-widest flex items-center gap-2">
                           <span className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse"></span> Active Trade Running
                       </p>
                       <span className="text-neutral-400 font-mono text-sm">{activeTrade.id}</span>
                   </div>
                   <p className="text-4xl font-medium tracking-tighter text-emerald-400 mb-2">
                       {activeTrade.decision} @ {activeTrade.entry_price}
                   </p>
                   <div className="flex gap-4 font-mono text-sm text-neutral-400 mt-4">
                       <div><span className="text-neutral-600">TARGET:</span> <span className="text-white">{activeTrade.target}</span></div>
                       <div><span className="text-neutral-600">STOP:</span> <span className="text-rose-400">{activeTrade.stop}</span></div>
                   </div>
                </div>
                <button 
                  onClick={() => closeTrade.mutate()}
                  className="mt-6 w-full py-4 bg-emerald-900/30 hover:bg-emerald-800/40 border border-emerald-500/50 text-emerald-400 font-mono tracking-widest uppercase transition-colors rounded"
                >
                  Book Profit & Close Trade
                </button>
             </div>
          ) : (
             <div className="col-span-2 bg-gradient-to-b from-neutral-900 to-black border border-neutral-800/60 rounded-xl p-8 relative overflow-hidden group flex flex-col justify-between">
                <div className={`absolute top-0 right-0 w-32 h-32 blur-3xl rounded-full translate-x-1/2 -translate-y-1/2 transition-transform group-hover:scale-150 duration-700 ${signal.decision === 'LONG' ? 'bg-emerald-500/20' : 'bg-rose-500/20'}`}></div>
                <div>
                    <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest mb-4">Current Intelligence Decision</p>
                    <div className="flex items-baseline space-x-4">
                        <p className={`text-6xl font-medium tracking-tighter ${signal.decision === 'LONG' ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {signal.decision}
                        </p>
                        <span className="text-neutral-400 font-mono text-xl">Grade: {signal.grade}</span>
                    </div>
                    <p className="text-neutral-400 text-sm mt-4 leading-relaxed font-mono">
                      Algorithmic Confidence: {signal.confidence}% | Expected RR: {signal.rr}x
                    </p>
                </div>
                
                {/* Manual Execution Action Cards */}
                <div className="grid grid-cols-2 gap-4 mt-8 relative z-10">
                    <button 
                       onClick={handleEnterTrade}
                       className="py-4 border border-neutral-700 bg-neutral-800 hover:bg-white hover:text-black transition-colors rounded font-mono tracking-widest uppercase text-sm flex flex-col items-center justify-center gap-1 group/btn"
                    >
                       <span>1. Enter Trade</span>
                       <span className="text-[9px] text-neutral-500 group-hover/btn:text-neutral-400">Execute on Exchange</span>
                    </button>
                    <button 
                       onClick={() => skipTrade.mutate()}
                       className="py-4 border border-neutral-800 bg-black hover:bg-neutral-900 transition-colors rounded font-mono tracking-widest uppercase text-sm flex flex-col items-center justify-center gap-1"
                    >
                       <span className="text-neutral-400">2. No Trade</span>
                       <span className="text-[9px] text-neutral-600">Skip this setup</span>
                    </button>
                </div>
             </div>
          )}

          {/* TRADE EXECUTION PARAMETERS PANEL */}
          <div className="col-span-2 bg-neutral-950 border border-neutral-800/60 rounded-xl p-8 flex flex-col justify-between">
             <div className="flex justify-between items-center mb-4">
                <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest">Execution Parameters</p>
                <span className="text-neutral-400 font-mono text-xs">Cur: {execution?.current_price ?? '--'}</span>
             </div>
             <div className="grid grid-cols-2 gap-4">
                <div>
                   <p className="text-[10px] uppercase tracking-widest text-neutral-600 mb-1">Entry Range</p>
                   <p className="text-lg font-mono text-white">{execution?.entry ?? '--'}</p>
                </div>
                <div>
                   <p className="text-[10px] uppercase tracking-widest text-neutral-600 mb-1">Stop Loss</p>
                   <p className="text-lg font-mono text-rose-400">{execution?.stop_loss ?? '--'}</p>
                </div>
                <div>
                   <p className="text-[10px] uppercase tracking-widest text-neutral-600 mb-1">Take Profit 1</p>
                   <p className="text-lg font-mono text-emerald-400">{execution?.tp1 ?? '--'}</p>
                </div>
                <div>
                   <p className="text-[10px] uppercase tracking-widest text-neutral-600 mb-1">Invalidation Trigger</p>
                   <p className="text-lg font-mono text-neutral-300">{execution?.invalidation ?? '--'}</p>
                </div>
             </div>
          </div>
        </div>

        {/* TRADE HISTORY SECTION */}
        {tradeHistory && tradeHistory.length > 0 && (
            <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl p-6">
                <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest mb-6">Trade History</p>
                <div className="overflow-x-auto">
                    <table className="w-full text-left font-mono text-sm text-neutral-400">
                        <thead>
                            <tr className="border-b border-neutral-800 text-[10px] uppercase tracking-widest text-neutral-600">
                                <th className="pb-3 font-normal">ID</th>
                                <th className="pb-3 font-normal">Decision</th>
                                <th className="pb-3 font-normal">Entry</th>
                                <th className="pb-3 font-normal">Target</th>
                                <th className="pb-3 font-normal text-right">Status</th>
                            </tr>
                        </thead>
                        <tbody>
                            {tradeHistory.map((trade: any) => (
                                <tr key={trade.id} className="border-b border-neutral-900 last:border-0">
                                    <td className="py-4 text-neutral-500">{trade.id}</td>
                                    <td className={`py-4 ${trade.decision === 'LONG' ? 'text-emerald-400' : 'text-rose-400'}`}>{trade.decision}</td>
                                    <td className="py-4 text-white">{trade.entry_price}</td>
                                    <td className="py-4">{trade.target}</td>
                                    <td className="py-4 text-right">
                                        <span className="bg-emerald-900/30 text-emerald-400 border border-emerald-900 px-2 py-1 rounded text-xs">
                                            {trade.status}
                                        </span>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </div>
        )}

        {/* PHASE 4.5 — EXECUTION INTELLIGENCE PANEL */}
        <ExecutionIntelligencePanel />

        {/* REASONING & MARKET STATE */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Why This Trade Exists */}
          <div className="col-span-1 bg-neutral-950 border border-neutral-800/60 rounded-xl p-8">
             <div className="flex items-center space-x-3 mb-6">
                <div className="w-1.5 h-1.5 bg-neutral-500 rounded-full"></div>
                <h2 className="text-sm font-mono uppercase tracking-widest text-neutral-400">Why This Trade Exists</h2>
             </div>
             <ul className="space-y-4">
                {reasoning?.map((r, idx) => (
                  <li key={idx} className="flex justify-between items-center border-b border-neutral-900 pb-3 last:border-0 last:pb-0">
                    <div>
                       <p className="font-mono text-neutral-300 text-sm">{r.reason}</p>
                       <p className="text-[9px] uppercase tracking-widest text-neutral-600">{r.engine}</p>
                    </div>
                    <span className="text-emerald-400 font-mono bg-emerald-900/20 px-2 py-1 rounded text-xs">+{r.contribution}</span>
                  </li>
                ))}
             </ul>
          </div>

          {/* Market State & Long vs Short Battle */}
          <div className="col-span-1 flex flex-col space-y-6">
              <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl p-6 flex-1">
                 <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest mb-4">Bull vs Bear Confluence</p>
                 <div className="flex justify-between items-end mb-2">
                    <span className="text-emerald-400 font-mono text-xl">{battle?.long_score ?? '--'}%</span>
                    <span className="text-rose-400 font-mono text-xl">{battle?.short_score ?? '--'}%</span>
                 </div>
                 <div className="w-full h-1 bg-rose-900/30 rounded overflow-hidden flex">
                    <div className="h-full bg-emerald-500" style={{ width: `${battle?.long_score ?? 50}%` }}></div>
                    <div className="h-full bg-rose-500 flex-1"></div>
                 </div>
              </div>

              <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl p-6 flex-1">
                 <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest mb-4">Market State</p>
                 <div className="grid grid-cols-2 gap-4">
                    <div>
                       <p className="text-[10px] text-neutral-600 uppercase font-mono mb-1">Regime</p>
                       <p className="text-sm text-neutral-300 font-mono">{state?.regime ?? '--'}</p>
                    </div>
                    <div>
                       <p className="text-[10px] text-neutral-600 uppercase font-mono mb-1">Trend</p>
                       <p className="text-sm text-neutral-300 font-mono">{state?.trend ?? '--'}</p>
                    </div>
                    <div>
                       <p className="text-[10px] text-neutral-600 uppercase font-mono mb-1">Volatility</p>
                       <p className="text-sm text-neutral-300 font-mono">{state?.volatility ?? '--'}</p>
                    </div>
                    <div>
                       <p className="text-[10px] text-neutral-600 uppercase font-mono mb-1">Health</p>
                       <p className="text-sm text-emerald-400 font-mono">{state?.market_health ?? '--'}</p>
                    </div>
                 </div>
              </div>
          </div>

          {/* AI Confidence & Lifecycle */}
          <div className="col-span-1 flex flex-col space-y-6">
             <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl p-6 flex-1">
                 <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest mb-4">AI Model Output</p>
                 <div className="flex justify-between items-baseline mb-4">
                    <span className="text-4xl text-white font-medium tracking-tighter">{ai?.confidence ?? '--'}%</span>
                    <span className="text-[10px] text-neutral-600 font-mono uppercase">{ai?.model_version ?? 'Unknown'}</span>
                 </div>
                 <p className="text-xs font-mono text-neutral-400">Validated against {ai?.historical_setups ?? '--'} historical analogues. Win Rate: {ai?.win_rate ?? '--'}%</p>
             </div>

             <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl p-6 flex-1">
                 <p className="text-neutral-500 text-xs font-mono uppercase tracking-widest mb-4">Trade Lifecycle</p>
                 <div className="flex items-center justify-between text-xs font-mono text-neutral-400">
                    <span className={lifecycle?.status === 'ACTIVE' ? 'text-emerald-400' : ''}>Created</span>
                    <span className="text-neutral-700">→</span>
                    <span className={lifecycle?.triggered_at ? 'text-emerald-400' : ''}>Triggered</span>
                    <span className="text-neutral-700">→</span>
                    <span className={lifecycle?.tp1_hit ? 'text-emerald-400' : ''}>TP1</span>
                    <span className="text-neutral-700">→</span>
                    <span className={lifecycle?.closed_at ? 'text-neutral-500' : ''}>Closed</span>
                 </div>
             </div>
          </div>
        </div>

      </div>
      <AlertCenter />
    </div>
  );
}
