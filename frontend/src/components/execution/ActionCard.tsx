"use client";

import { useState } from 'react';
import { useNewSetupMutation, useInvalidatePlanMutation, useEnterTradeMutation, useSkipTradeMutation } from '@/hooks/queries';

/**
 * ActionCard
 *
 * The PRIMARY action element of the execution terminal.
 * Shows exactly what the trader should do RIGHT NOW.
 *
 * States:
 *   WAITING      → amber banner: Wait for retest, zone + distance shown
 *   APPROACHING  → cyan banner: Price approaching, get ready
 *   ENTER_NOW    → green flashing banner: ENTER NOW — confirm or skip
 *   MISSED       → neutral: Trade missed, option to request new setup
 *   INVALIDATED  → red: SL broken, do not trade, option for new setup
 */

interface ActionCardProps {
  actionCard: {
    status: string;
    color: string;
    headline: string;
    subline: string;
    show_enter: boolean;
    show_skip: boolean;
    show_new: boolean;
    entry_low: number;
    entry_high: number;
    stop_loss: number;
    tp1: number;
    tp2: number;
  };
  plan?: {
    snapshot_id?: string;
    plan_age_minutes?: number;
    price_at_setup?: number;
    stop_loss?: number;
    tp1?: number;
    tp2?: number;
    tp3?: number;
    expected_rr?: number;
    confidence?: string;
    direction?: string;
  };
  currentPrice?: number;
}

// Pulsing animation for the ENTER NOW state
const PULSE_RING_CLASS = "animate-ping absolute inline-flex h-full w-full rounded-full opacity-75";

export function ActionCard({ actionCard, plan, currentPrice }: ActionCardProps) {
  const [confirming, setConfirming] = useState(false);
  const newSetup = useNewSetupMutation();
  const invalidate = useInvalidatePlanMutation();
  const enterTrade = useEnterTradeMutation();
  const skipTrade = useSkipTradeMutation();

  const status = actionCard?.status ?? 'WAITING';

  const colorMap: Record<string, { border: string; bg: string; text: string; badge: string }> = {
    ENTER_NOW:   {
      border: 'border-emerald-500',
      bg:     'bg-gradient-to-br from-emerald-950/60 to-black',
      text:   'text-emerald-400',
      badge:  'bg-emerald-500/20 border-emerald-500/40 text-emerald-300',
    },
    APPROACHING: {
      border: 'border-cyan-600/70',
      bg:     'bg-gradient-to-br from-cyan-950/40 to-black',
      text:   'text-cyan-400',
      badge:  'bg-cyan-900/30 border-cyan-700/40 text-cyan-300',
    },
    WAITING: {
      border: 'border-amber-700/50',
      bg:     'bg-neutral-950',
      text:   'text-amber-400',
      badge:  'bg-amber-900/20 border-amber-800/40 text-amber-400',
    },
    MISSED: {
      border: 'border-neutral-700',
      bg:     'bg-neutral-950',
      text:   'text-neutral-400',
      badge:  'bg-neutral-900 border-neutral-700 text-neutral-400',
    },
    INVALIDATED: {
      border: 'border-rose-700/60',
      bg:     'bg-gradient-to-br from-rose-950/20 to-black',
      text:   'text-rose-400',
      badge:  'bg-rose-900/20 border-rose-800/40 text-rose-400',
    },
  };

  const colors = colorMap[status] ?? colorMap['WAITING'];

  const handleConfirmEntry = () => {
    setConfirming(true);
    enterTrade.mutate({
      price:    actionCard.entry_low,
      target:   actionCard.tp2,
      stop:     actionCard.stop_loss,
      decision: plan?.direction ?? 'LONG',
    });
    setTimeout(() => setConfirming(false), 2000);
  };

  const handleSkip = () => {
    skipTrade.mutate();
  };

  const handleNewSetup = () => {
    newSetup.mutate();
  };

  return (
    <div className={`relative rounded-xl border-2 ${colors.border} ${colors.bg} p-6 overflow-hidden transition-all duration-300`}>

      {/* Pulsing ring for ENTER NOW state */}
      {status === 'ENTER_NOW' && (
        <div className="absolute inset-0 rounded-xl">
          <div className="absolute inset-0 rounded-xl border-2 border-emerald-500/40 animate-pulse" />
        </div>
      )}

      <div className="relative z-10">

        {/* Status indicator dot + headline */}
        <div className="flex items-center gap-3 mb-4">
          <div className="relative flex items-center justify-center w-3 h-3">
            {status === 'ENTER_NOW' && (
              <span className={`${PULSE_RING_CLASS} bg-emerald-400`} />
            )}
            <span className={`relative inline-flex rounded-full w-2.5 h-2.5 ${
              status === 'ENTER_NOW'  ? 'bg-emerald-400' :
              status === 'APPROACHING'? 'bg-cyan-400'    :
              status === 'WAITING'    ? 'bg-amber-400'   :
              status === 'INVALIDATED'? 'bg-rose-500'    :
              'bg-neutral-500'
            }`} />
          </div>
          <h2 className={`text-base font-mono font-semibold uppercase tracking-widest ${colors.text}`}>
            {actionCard?.headline ?? 'LOADING…'}
          </h2>
        </div>

        {/* Subline */}
        <p className="text-sm font-mono text-neutral-400 mb-5 leading-relaxed">
          {actionCard?.subline}
        </p>

        {/* ENTER NOW: show frozen levels prominently */}
        {status === 'ENTER_NOW' && plan && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
            {[
              { label: 'Entry Zone',  val: `${actionCard.entry_low?.toFixed(3)} – ${actionCard.entry_high?.toFixed(3)}`, col: 'text-emerald-300' },
              { label: 'Stop Loss',   val: plan.stop_loss?.toFixed(3),  col: 'text-rose-400' },
              { label: 'TP1',         val: plan.tp1?.toFixed(3),         col: 'text-cyan-400' },
              { label: 'Expected RR', val: `${plan.expected_rr?.toFixed(2)}x`, col: 'text-emerald-400' },
            ].map(({ label, val, col }) => (
              <div key={label} className="bg-black/40 rounded-lg p-3 border border-neutral-800/60">
                <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-1">{label}</p>
                <p className={`text-sm font-mono font-semibold ${col}`}>{val ?? '—'}</p>
              </div>
            ))}
          </div>
        )}

        {/* APPROACHING: show zone + distance */}
        {status === 'APPROACHING' && (
          <div className="flex items-center gap-6 mb-5">
            <div>
              <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-1">Zone</p>
              <p className="text-sm font-mono text-cyan-300">
                {actionCard.entry_low?.toFixed(3)} – {actionCard.entry_high?.toFixed(3)}
              </p>
            </div>
            {currentPrice && (
              <div>
                <p className="text-[9px] uppercase tracking-widest text-neutral-600 mb-1">Current</p>
                <p className="text-sm font-mono text-white">{currentPrice.toFixed(3)}</p>
              </div>
            )}
          </div>
        )}

        {/* WAITING: show zone quietly */}
        {status === 'WAITING' && (
          <div className="flex items-center gap-6 mb-5 text-xs font-mono">
            <div>
              <span className="text-neutral-700">ZONE: </span>
              <span className="text-amber-300/70">
                {actionCard.entry_low?.toFixed(3)} – {actionCard.entry_high?.toFixed(3)}
              </span>
            </div>
            <div>
              <span className="text-neutral-700">SL: </span>
              <span className="text-rose-500/70">{actionCard.stop_loss?.toFixed(3)}</span>
            </div>
            <div>
              <span className="text-neutral-700">TP2: </span>
              <span className="text-emerald-500/70">{actionCard.tp2?.toFixed(3)}</span>
            </div>
          </div>
        )}

        {/* Action buttons */}
        <div className="flex flex-wrap gap-3">
          {actionCard?.show_enter && (
            <button
              id="confirm-entry-btn"
              onClick={handleConfirmEntry}
              disabled={confirming}
              className={`flex-1 py-3.5 px-6 rounded-lg font-mono text-sm uppercase tracking-widest font-semibold transition-all
                bg-emerald-500 hover:bg-emerald-400 text-black
                disabled:opacity-60 disabled:cursor-not-allowed
                shadow-lg shadow-emerald-900/40`}
            >
              {confirming ? 'Confirming…' : '✓ Confirm Entry'}
            </button>
          )}

          {actionCard?.show_skip && (
            <button
              id="skip-setup-btn"
              onClick={handleSkip}
              className="py-3.5 px-6 rounded-lg font-mono text-sm uppercase tracking-widest border border-neutral-700
                text-neutral-400 hover:border-neutral-600 hover:text-neutral-300 transition-colors"
            >
              ✕ Skip Setup
            </button>
          )}

          {actionCard?.show_new && (
            <button
              id="new-setup-btn"
              onClick={handleNewSetup}
              disabled={newSetup.isPending}
              className="flex-1 py-3.5 px-6 rounded-lg font-mono text-sm uppercase tracking-widest border
                border-neutral-700 text-neutral-400 hover:border-neutral-500 hover:text-neutral-200
                disabled:opacity-60 transition-colors"
            >
              {newSetup.isPending ? 'Generating…' : '↺ Request New Setup'}
            </button>
          )}
        </div>

        {/* Plan metadata footer */}
        {plan?.snapshot_id && (
          <div className="mt-4 pt-4 border-t border-neutral-900/80 flex justify-between items-center">
            <span className="text-[9px] font-mono text-neutral-700 uppercase tracking-widest">
              Plan {plan.snapshot_id}
            </span>
            <span className="text-[9px] font-mono text-neutral-700">
              Frozen {plan.plan_age_minutes?.toFixed(0)}m ago @ {plan.price_at_setup?.toFixed(3)}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
