"use client";

import { useState } from 'react';
import { useExecutionPlan, useTradeScenarios, useMarketContext, usePlanInfo, useMissedTrades, useNewSetupMutation, useInvalidatePlanMutation } from '@/hooks/queries';
import { ActionCard } from '@/components/execution/ActionCard';

// ─── Scenario card ────────────────────────────────────────────────────────────
function ScenarioCard({ s, chosen }: { s: any; chosen: string }) {
  const isChosen = s.label === chosen;
  return (
    <div className={`rounded-xl p-5 border transition-all ${
      isChosen
        ? 'border-emerald-500/50 bg-gradient-to-b from-emerald-950/40 to-black'
        : 'border-neutral-800/60 bg-neutral-950'
    }`}>
      <div className="flex justify-between items-center mb-3">
        <div className="flex items-center gap-2">
          <span className={`text-[9px] font-mono uppercase tracking-widest px-2 py-0.5 rounded border ${
            isChosen ? 'bg-emerald-900/50 border-emerald-600/50 text-emerald-400' : 'border-neutral-700 text-neutral-500'
          }`}>
            Scenario {s.label}
          </span>
          <span className="text-[9px] font-mono text-neutral-600 uppercase">{s.style}</span>
        </div>
        <span className={`text-xs font-mono font-medium ${
          s.grade === 'A+' ? 'text-emerald-400' : s.grade === 'A' ? 'text-cyan-400' : 'text-neutral-400'
        }`}>{s.grade}</span>
      </div>

      {/* Entry, RR, Probability — FROZEN values */}
      <div className="grid grid-cols-3 gap-3 mb-3">
        <div>
          <p className="text-[9px] text-neutral-600 uppercase tracking-widest mb-1">Entry</p>
          <p className="text-sm font-mono text-white font-medium">{s.entry?.toFixed(3)}</p>
          <p className="text-[8px] text-neutral-700 font-mono uppercase">frozen</p>
        </div>
        <div>
          <p className="text-[9px] text-neutral-600 uppercase tracking-widest mb-1">RR</p>
          <p className="text-sm font-mono text-emerald-400 font-medium">{s.rr?.toFixed(2)}x</p>
        </div>
        <div>
          <p className="text-[9px] text-neutral-600 uppercase tracking-widest mb-1">Probability</p>
          <p className="text-sm font-mono text-cyan-400 font-medium">{s.probability?.toFixed(1)}%</p>
        </div>
      </div>

      <div className="flex gap-4 font-mono text-xs text-neutral-500">
        <span><span className="text-neutral-700">SL</span> {s.stop_loss?.toFixed(3)}</span>
        <span><span className="text-neutral-700">TP1</span> {s.tp1?.toFixed(3)}</span>
        <span><span className="text-neutral-700">TP2</span> {s.tp2?.toFixed(3)}</span>
      </div>

      {isChosen && (
        <div className="mt-3 pt-3 border-t border-emerald-900/40">
          <p className="text-[9px] text-emerald-500 uppercase font-mono tracking-widest">
            ✓ Chosen — Highest Expected Value
          </p>
        </div>
      )}
    </div>
  );
}

// ─── Context bias tile ────────────────────────────────────────────────────────
function BiasTile({ tf, bias }: { tf: string; bias?: string }) {
  const bull = bias?.includes("BULL");
  const bear = bias?.includes("BEAR");
  return (
    <div className={`rounded-xl p-5 border text-center ${
      bull ? 'border-emerald-800/60 bg-emerald-950/20' :
      bear ? 'border-rose-800/60    bg-rose-950/20'    :
             'border-neutral-800/60 bg-neutral-950'
    }`}>
      <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-2">{tf}</p>
      <p className={`text-sm font-mono font-medium ${
        bull ? 'text-emerald-400' : bear ? 'text-rose-400' : 'text-neutral-400'
      }`}>{bias ?? 'NEUTRAL'}</p>
    </div>
  );
}

// ─── Frozen plan badge ─────────────────────────────────────────────────────────
function FrozenPlanBadge({ planInfo }: { planInfo: any }) {
  if (!planInfo?.has_active_plan) return null;
  return (
    <div className="flex items-center gap-3 px-4 py-2 bg-neutral-900 border border-neutral-800 rounded-lg">
      <span className="w-1.5 h-1.5 bg-neutral-600 rounded-full" />
      <span className="text-[9px] font-mono text-neutral-500 uppercase tracking-widest">
        Plan Frozen @ {planInfo.price_at_setup?.toFixed(3)}
      </span>
      <span className="text-[9px] font-mono text-neutral-700">
        {planInfo.plan_age_minutes?.toFixed(0)}m ago
      </span>
    </div>
  );
}

// ─── Main Component ──────────────────────────────────────────────────────────
export function ExecutionIntelligencePanel() {
  const [tab, setTab] = useState<'brief' | 'scenarios' | 'context' | 'history'>('brief');

  const { data: plan,     isLoading: planLoading }  = useExecutionPlan();
  const { data: scenarios }                          = useTradeScenarios();
  const { data: ctx }                                = useMarketContext();
  const { data: planInfo }                           = usePlanInfo();
  const { data: missed }                             = useMissedTrades();

  const newSetup     = useNewSetupMutation();
  const invalidate   = useInvalidatePlanMutation();

  if (planLoading) {
    return (
      <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl p-8 flex items-center justify-center">
        <div className="w-5 h-5 border-2 border-neutral-700 border-t-emerald-500 rounded-full animate-spin mr-3" />
        <span className="text-neutral-500 font-mono text-sm">Loading execution terminal…</span>
      </div>
    );
  }

  const actionCard   = plan?.action_card;
  const status       = plan?.status ?? 'WAITING_FOR_RETEST';
  const isInZone     = plan?.is_in_zone ?? false;
  const isMissed     = status === 'TRADE_MISSED';
  const isInvalidated= status === 'INVALIDATED';

  return (
    <div className="bg-neutral-950 border border-neutral-800/60 rounded-xl overflow-hidden">

      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <div className="border-b border-neutral-900 p-6 flex flex-wrap justify-between items-center gap-4">
        <div>
          <p className="text-[9px] font-mono uppercase tracking-widest text-neutral-500 mb-1">
            Phase 4.5 · Immutable Trade Planner
          </p>
          <h3 className="text-lg font-medium text-white tracking-tight">
            Execution Intelligence Terminal
          </h3>
        </div>

        <div className="flex items-center gap-4">
          <FrozenPlanBadge planInfo={planInfo} />

          {/* Manual controls */}
          <div className="flex gap-2">
            <button
              id="invalidate-plan-btn"
              onClick={() => invalidate.mutate('Manual invalidation by trader')}
              disabled={invalidate.isPending || !plan?.snapshot_id}
              className="text-[9px] font-mono uppercase tracking-widest px-3 py-1.5 border border-neutral-800
                text-neutral-600 hover:text-rose-400 hover:border-rose-900 rounded transition-colors
                disabled:opacity-30 disabled:cursor-not-allowed"
            >
              Invalidate
            </button>
            <button
              id="new-setup-btn-header"
              onClick={() => newSetup.mutate()}
              disabled={newSetup.isPending}
              className="text-[9px] font-mono uppercase tracking-widest px-3 py-1.5 border border-neutral-800
                text-neutral-600 hover:text-emerald-400 hover:border-emerald-900 rounded transition-colors
                disabled:opacity-30 disabled:cursor-not-allowed"
            >
              {newSetup.isPending ? 'Generating…' : 'New Setup'}
            </button>
          </div>
        </div>
      </div>

      {/* ── ACTION CARD (always visible) ──────────────────────────────────── */}
      {actionCard && (
        <div className="p-6 border-b border-neutral-900">
          <ActionCard
            actionCard={actionCard}
            plan={plan}
            currentPrice={plan?.current_price}
          />
        </div>
      )}

      {/* ── Tabs ─────────────────────────────────────────────────────────── */}
      <div className="flex border-b border-neutral-900">
        {([
          ['brief',    'Execution Brief'],
          ['scenarios','Scenarios'],
          ['context',  'HTF Context'],
          ['history',  'Missed Trades'],
        ] as const).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`px-6 py-3 text-xs font-mono uppercase tracking-widest transition-colors ${
              tab === key
                ? 'text-white border-b-2 border-emerald-500'
                : 'text-neutral-500 hover:text-neutral-300'
            }`}
          >
            {label}
            {key === 'history' && missed?.total_missed > 0 && (
              <span className="ml-2 text-[8px] bg-neutral-800 text-neutral-500 rounded px-1">
                {missed.total_missed}
              </span>
            )}
          </button>
        ))}
      </div>

      <div className="p-6">

        {/* ── Tab: Execution Brief ─────────────────────────────────────────── */}
        {tab === 'brief' && plan && (
          <div className="space-y-6">

            {/* Frozen levels banner */}
            <div className="flex items-center gap-2 text-[9px] font-mono text-neutral-600 uppercase tracking-widest">
              <span className="w-1 h-1 bg-neutral-700 rounded-full" />
              The following levels are FROZEN. They do not change with price.
            </div>

            {/* Core levels — FROZEN */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                { label: "Entry Zone",     val: plan.optimal_entry_zone,                color: "text-cyan-400" },
                { label: "Stop Loss",      val: plan.stop_loss?.toFixed(3),             color: "text-rose-400" },
                { label: "TP2 (Primary)",  val: plan.tp2?.toFixed(3),                   color: "text-emerald-400" },
                { label: "Expected RR",    val: `${plan.expected_rr?.toFixed(2)}x`,     color: "text-emerald-400" },
              ].map(({ label, val, color }) => (
                <div key={label} className="bg-neutral-900 rounded-lg p-4 border border-neutral-800/60">
                  <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-2">{label}</p>
                  <p className={`text-base font-mono font-medium ${color}`}>{val ?? '—'}</p>
                  <p className="text-[8px] text-neutral-700 font-mono mt-1 uppercase">frozen</p>
                </div>
              ))}
            </div>

            {/* All TP levels + probability */}
            <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
              {[
                { label: "TP 1",       val: plan.tp1?.toFixed(3),        color: "text-emerald-300" },
                { label: "TP 2",       val: plan.tp2?.toFixed(3),        color: "text-emerald-400" },
                { label: "TP 3",       val: plan.tp3?.toFixed(3),        color: "text-emerald-500" },
                { label: "Probability",val: `${plan.probability?.toFixed(1)}%`, color: "text-cyan-400" },
                { label: "Confidence", val: plan.confidence,              color: plan.confidence === 'A+' ? 'text-emerald-400' : 'text-neutral-300' },
              ].map(({ label, val, color }) => (
                <div key={label} className="bg-neutral-900 rounded-lg p-4 border border-neutral-800/60">
                  <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-2">{label}</p>
                  <p className={`text-base font-mono font-medium ${color}`}>{val ?? '—'}</p>
                </div>
              ))}
            </div>

            {/* Live section — only these change */}
            <div className="bg-neutral-900/40 rounded-lg p-4 border border-neutral-800/30">
              <p className="text-[9px] font-mono uppercase tracking-widest text-neutral-600 mb-3">
                Live Market Position (updates every 5s)
              </p>
              <div className="flex flex-wrap gap-6">
                <div>
                  <p className="text-[9px] text-neutral-700 mb-1 uppercase font-mono">Current Price</p>
                  <p className="text-xl font-mono text-white font-medium">{plan.current_price?.toFixed(3)}</p>
                </div>
                <div>
                  <p className="text-[9px] text-neutral-700 mb-1 uppercase font-mono">Distance to Zone</p>
                  <p className="text-xl font-mono text-amber-400 font-medium">{plan.pct_to_entry}</p>
                </div>
                <div>
                  <p className="text-[9px] text-neutral-700 mb-1 uppercase font-mono">Action</p>
                  <p className={`text-xl font-mono font-semibold ${
                    plan.action === 'ENTER NOW' ? 'text-emerald-400' :
                    plan.action === 'WAIT'       ? 'text-amber-400'   :
                    plan.action === 'TRADE MISSED' ? 'text-neutral-400' :
                    'text-rose-400'
                  }`}>{plan.action}</p>
                </div>
              </div>
            </div>

            {/* SMC Score */}
            <div className="flex flex-wrap gap-6 items-center">
              <div className="flex items-center gap-3">
                <span className="text-neutral-600 font-mono text-xs">SMC Score</span>
                <div className="flex items-center gap-2">
                  <div className="h-1.5 w-32 bg-neutral-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-cyan-600 to-emerald-500 rounded-full transition-all"
                      style={{ width: `${Math.min(plan.smart_score ?? 0, 100)}%` }}
                    />
                  </div>
                  <span className="text-xs font-mono text-neutral-300">{plan.smart_score?.toFixed(0)}/100</span>
                </div>
              </div>
              {ctx && (
                <div className={`inline-flex items-center gap-3 px-4 py-2 rounded-lg border ${
                  ctx.alignment === 'ALIGNED_BULLISH' ? 'border-emerald-700 bg-emerald-950/40 text-emerald-400' :
                  ctx.alignment === 'ALIGNED_BEARISH' ? 'border-rose-700 bg-rose-950/40 text-rose-400' :
                  'border-neutral-700 bg-neutral-900 text-neutral-400'
                }`}>
                  <span className="text-xs font-mono uppercase tracking-widest">
                    {ctx.alignment?.replace(/_/g, ' ')}
                  </span>
                  <span className="text-[10px] font-mono opacity-70">{ctx.context_score?.toFixed(0)}/100</span>
                </div>
              )}
            </div>

            {/* Confluence reasons */}
            {plan.reasons?.length > 0 && (
              <div className="bg-neutral-900/50 rounded-lg p-4 border border-neutral-800/40">
                <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-3">Setup Confluence</p>
                <ul className="space-y-1.5">
                  {plan.reasons.map((r: string, i: number) => (
                    <li key={i} className="text-xs font-mono text-neutral-300 flex gap-2">
                      <span className="text-emerald-700">›</span>{r}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Invalidation conditions */}
            {plan.invalidation_levels?.length > 0 && (
              <div className="bg-rose-950/10 rounded-lg p-4 border border-rose-900/30">
                <p className="text-[9px] uppercase tracking-widest text-rose-700 mb-3">
                  Trade Invalidation Conditions
                </p>
                <ul className="space-y-1.5">
                  {plan.invalidation_levels.map((r: string, i: number) => (
                    <li key={i} className="text-xs font-mono text-rose-400/80 flex gap-2">
                      <span className="text-rose-700">✕</span>{r}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {/* ── Tab: Scenarios ─────────────────────────────────────────────────── */}
        {tab === 'scenarios' && scenarios && (
          <div className="space-y-4">
            <div className="flex items-center justify-between mb-2">
              <div>
                <p className="text-xs font-mono text-neutral-500">
                  3 independent execution scenarios — FROZEN at plan creation
                </p>
                <p className="text-[9px] font-mono text-neutral-700 mt-1">
                  Built when SOL was at {scenarios.price_at_setup?.toFixed(3)} | Plan ID: {scenarios.snapshot_id}
                </p>
              </div>
              <span className="text-[9px] font-mono text-neutral-600 uppercase">
                Chosen: Scenario {scenarios.chosen_scenario}
              </span>
            </div>
            {scenarios.scenarios?.map((s: any) => (
              <ScenarioCard key={s.label} s={s} chosen={scenarios.chosen_scenario} />
            ))}
          </div>
        )}

        {/* ── Tab: HTF Context ──────────────────────────────────────────────── */}
        {tab === 'context' && ctx && (
          <div className="space-y-6">
            <p className="text-[9px] font-mono text-neutral-600 uppercase tracking-widest">
              HTF bias evaluated when setup was detected — not recalculated
            </p>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <BiasTile tf="Daily" bias={ctx.daily_bias} />
              <BiasTile tf="4H"    bias={ctx.h4_bias}    />
              <BiasTile tf="1H"    bias={ctx.h1_bias}    />
              <BiasTile tf="15M"   bias={ctx.m15_bias}   />
            </div>

            <div className="bg-neutral-900/50 rounded-lg p-5 border border-neutral-800/40">
              <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-3">Narrative</p>
              <pre className="text-xs font-mono text-neutral-300 whitespace-pre-wrap leading-relaxed">
                {ctx.narrative}
              </pre>
            </div>

            {ctx.note && (
              <p className="text-[9px] font-mono text-neutral-700 italic">{ctx.note}</p>
            )}
          </div>
        )}

        {/* ── Tab: Missed Trades ────────────────────────────────────────────── */}
        {tab === 'history' && (
          <div className="space-y-4">
            {!missed || missed.total_missed === 0 ? (
              <div className="text-center py-12">
                <p className="text-neutral-600 font-mono text-sm">No missed trades recorded.</p>
                <p className="text-neutral-700 font-mono text-xs mt-2">
                  Missed trades appear when price runs without touching the entry zone.
                </p>
              </div>
            ) : (
              <>
                <div className="bg-neutral-900/50 rounded-lg p-4 border border-neutral-800/40 mb-4">
                  <p className="text-xs font-mono text-neutral-400 leading-relaxed">
                    {missed.discipline_note}
                  </p>
                </div>
                {missed.missed_trades?.map((t: any, i: number) => (
                  <div key={i} className="rounded-xl p-5 border border-neutral-800/60 bg-neutral-950">
                    <div className="flex justify-between items-start mb-3">
                      <div>
                        <span className="text-[9px] font-mono text-neutral-600 uppercase">
                          {t.snapshot_id} · {t.direction}
                        </span>
                        <p className="text-sm font-mono text-neutral-300 mt-1">
                          Zone: {t.zone_low?.toFixed(3)} – {t.zone_high?.toFixed(3)}
                        </p>
                      </div>
                      <span className={`text-[9px] font-mono px-2 py-1 rounded border ${
                        t.chase_would_profit
                          ? 'border-amber-800 text-amber-500 bg-amber-950/20'
                          : 'border-emerald-900 text-emerald-600 bg-emerald-950/10'
                      }`}>
                        {t.chase_would_profit ? 'Chase would work*' : 'Correct to miss'}
                      </span>
                    </div>
                    <div className="flex gap-4 text-xs font-mono text-neutral-600">
                      <span>Setup @ {t.price_at_setup?.toFixed(3)}</span>
                      <span>Ran to {t.price_when_missed?.toFixed(3)}</span>
                      {t.chase_would_profit && (
                        <span className="text-amber-700">
                          Chase RR: {t.chase_rr?.toFixed(2)}x (damaged)
                        </span>
                      )}
                    </div>
                    <p className="text-[9px] font-mono text-neutral-700 mt-2 italic">{t.lesson}</p>
                  </div>
                ))}
              </>
            )}
          </div>
        )}

      </div>
    </div>
  );
}
