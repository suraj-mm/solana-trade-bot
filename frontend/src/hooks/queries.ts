import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ApiClient } from '../services/apiClient';
import * as Types from '../lib/api/types';

export const useCurrentSignal = () => {
  return useQuery({
    queryKey: ['currentSignal'],
    queryFn: () => ApiClient.fetch<Types.CurrentSignal>('/signals/current'),
    refetchInterval: 10000,
  });
};

export const useSignalExecution = () => {
  return useQuery({
    queryKey: ['signalExecution'],
    queryFn: () => ApiClient.fetch<Types.SignalExecution>('/signals/execution'),
    // No auto-refetch — execution levels are frozen in the plan
    staleTime: Infinity,
  });
};

export const useSignalReasoning = () => {
  return useQuery({
    queryKey: ['signalReasoning'],
    queryFn: () => ApiClient.fetch<Types.SignalReasoning[]>('/signals/reasoning'),
  });
};

export const useMarketBattle = () => {
  return useQuery({
    queryKey: ['marketBattle'],
    queryFn: () => ApiClient.fetch<Types.MarketBattle>('/market/battle'),
  });
};

export const useMarketState = () => {
  return useQuery({
    queryKey: ['marketState'],
    queryFn: () => ApiClient.fetch<Types.MarketState>('/market/state'),
  });
};

export const useAiConfidence = () => {
  return useQuery({
    queryKey: ['aiConfidence'],
    queryFn: () => ApiClient.fetch<Types.AiConfidence>('/ai/confidence'),
  });
};

export const useSignalLifecycle = () => {
  return useQuery({
    queryKey: ['signalLifecycle'],
    queryFn: () => ApiClient.fetch<Types.SignalLifecycle>('/signals/lifecycle'),
  });
};

export const useChartOverlays = () => {
  return useQuery({
    queryKey: ['chartOverlays'],
    queryFn: () => ApiClient.fetch<Types.ChartOverlay>('/chart/overlays'),
  });
};

export const useSystemHealth = () => {
    return useQuery({
        queryKey: ['systemHealth'],
        queryFn: () => ApiClient.fetch<Types.HealthStatus>('/health'),
        refetchInterval: 5000,
    });
};

export const useActiveTrade = () => {
    return useQuery({
        queryKey: ['activeTrade'],
        queryFn: () => ApiClient.fetch<Types.TradeOverride | null>('/trade/active'),
        refetchInterval: 5000,
    });
};

export const useTradeHistory = () => {
    return useQuery({
        queryKey: ['tradeHistory'],
        queryFn: () => ApiClient.fetch<Types.TradeOverride[]>('/trade/history'),
        refetchInterval: 10000,
    });
};

export const useEnterTradeMutation = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (payload: any) => ApiClient.fetch('/trade/enter', {
            method: 'POST',
            body: JSON.stringify(payload),
        }),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: ['activeTrade'] })
    });
};

export const useSkipTradeMutation = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => ApiClient.fetch('/trade/skip', { method: 'POST' }),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: ['activeTrade'] })
    });
};

export const useCloseTradeMutation = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => ApiClient.fetch('/trade/close', { method: 'POST' }),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['activeTrade'] });
            queryClient.invalidateQueries({ queryKey: ['tradeHistory'] });
        }
    });
};

// ── Phase 4.5: Immutable Execution Intelligence Hooks ────────────────────────

/**
 * useExecutionPlan
 *
 * IMPORTANT: The plan data (entry, SL, TP) is FROZEN by the backend.
 * Refetch is intentionally fast so the STATUS and DISTANCE TO ZONE
 * update in near-real-time — but the plan levels never change.
 *
 * What changes on each fetch:
 *   - current_price
 *   - status (WAITING / IN_ZONE / MISSED / INVALIDATED)
 *   - action (WAIT / ENTER NOW / DO NOT TRADE)
 *   - distance_to_zone
 *   - action_card
 *
 * What does NOT change:
 *   - entry_zone_low / entry_zone_high
 *   - stop_loss
 *   - tp1 / tp2 / tp3
 *   - probability
 *   - scenarios
 */
export const useExecutionPlan = () => {
    return useQuery({
        queryKey: ['executionPlan'],
        queryFn:  () => ApiClient.fetch<any>('/signals/execution-plan'),
        refetchInterval: 5000,   // 5s: fast enough for status updates
        // Keep the plan data cached — it's frozen. Don't re-fetch on window focus
        refetchOnWindowFocus: false,
    });
};

/**
 * useTradeScenarios
 *
 * Returns the 3 frozen scenarios. No auto-refetch — they never change.
 * Only manually refresh when a new plan is created.
 */
export const useTradeScenarios = () => {
    return useQuery({
        queryKey: ['tradeScenarios'],
        queryFn:  () => ApiClient.fetch<any>('/signals/scenarios'),
        staleTime: 60 * 1000,    // 1 minute — scenarios are frozen, only stale if plan changes
        refetchOnWindowFocus: false,
    });
};

/**
 * useMarketContext
 *
 * Returns the HTF context FROZEN at plan creation time.
 * No auto-refetch.
 */
export const useMarketContext = () => {
    return useQuery({
        queryKey: ['marketContext'],
        queryFn:  () => ApiClient.fetch<any>('/signals/context'),
        staleTime: 60 * 1000,
        refetchOnWindowFocus: false,
    });
};

/**
 * usePlanInfo
 *
 * Metadata: when was plan frozen, price at setup, age in minutes.
 * Refreshes every 30s so the age counter stays current.
 */
export const usePlanInfo = () => {
    return useQuery({
        queryKey: ['planInfo'],
        queryFn:  () => ApiClient.fetch<any>('/signals/plan-info'),
        refetchInterval: 30000,
    });
};

/**
 * useMissedTrades
 * History of setups that were not taken because price ran away.
 */
export const useMissedTrades = () => {
    return useQuery({
        queryKey: ['missedTrades'],
        queryFn:  () => ApiClient.fetch<any>('/signals/missed-trades'),
        refetchInterval: 30000,
    });
};

/**
 * useInvalidatePlanMutation
 * Manually kill the active plan (trader sees structural change).
 */
export const useInvalidatePlanMutation = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (reason?: string) => ApiClient.fetch('/signals/invalidate-plan', {
            method: 'POST',
            body: JSON.stringify({ reason: reason ?? 'Manual invalidation by trader' }),
        }),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['executionPlan'] });
            queryClient.invalidateQueries({ queryKey: ['planInfo'] });
        }
    });
};

/**
 * useNewSetupMutation
 * Force-generate a new trade plan from current price.
 */
export const useNewSetupMutation = () => {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => ApiClient.fetch('/signals/new-setup', { method: 'POST' }),
        onSuccess: () => {
            // Invalidate all plan-related queries so they refetch with the new plan
            queryClient.invalidateQueries({ queryKey: ['executionPlan'] });
            queryClient.invalidateQueries({ queryKey: ['tradeScenarios'] });
            queryClient.invalidateQueries({ queryKey: ['marketContext'] });
            queryClient.invalidateQueries({ queryKey: ['planInfo'] });
        }
    });
};
