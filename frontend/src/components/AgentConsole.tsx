import { useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  FileCheck2,
  Send,
  Sparkles,
} from 'lucide-react';
import { motion } from 'motion/react';
import type { AgentRunResponse } from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import SpotlightCard from './reactbits/SpotlightCard/SpotlightCard';
import { FormattedBriefing } from './FormattedBriefing';
import { StatusBadge } from './StatusBadge';

interface AgentConsoleProps {
  result: AgentRunResponse | null;
  onResult: (res: AgentRunResponse) => void;
  onRunAgent: (payload: {
    message: string;
    create_draft_pos: boolean;
    use_llm: boolean;
  }) => Promise<AgentRunResponse>;
  onOpenApprovals: () => void;
}

const PRESET_PROMPTS = [
  {
    label: 'AED 10,000 Monthly Reorder',
    text: 'I have AED 10,000 available for purchasing this month. Check my inventory and recommend which products I should reorder. Consider supplier prices, minimum order quantities and delivery times.',
  },
  {
    label: 'AED 4,500 Tight Budget Test',
    text: 'I only have AED 4,500 for purchasing right now. Recommend the highest-priority reorders and draft purchase orders.',
  },
  {
    label: 'Overdue Invoices Check',
    text: 'Check overdue customer invoices and summarize receivables that need follow-up.',
  },
];

export function AgentConsole({
  result,
  onResult,
  onRunAgent,
  onOpenApprovals,
}: AgentConsoleProps) {
  const [message, setMessage] = useState(PRESET_PROMPTS[0].text);
  const [createDraftPos, setCreateDraftPos] = useState(true);
  const [useLlm, setUseLlm] = useState(true);
  const [running, setRunning] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!message.trim() || running) return;
    setRunning(true);
    triggerHaptic('medium');
    try {
      const response = await onRunAgent({
        message: message.trim(),
        create_draft_pos: createDraftPos,
        use_llm: useLlm,
      });
      onResult(response);
      triggerHaptic('success');
    } catch {
      triggerHaptic('error');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <SpotlightCard
        theme="dark"
        spotlightColor="rgba(74, 222, 128, 0.14)"
        borderGlow={0.65}
        className="amicro-card rounded-3xl p-6"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex size-10 items-center justify-center rounded-2xl border border-[#4ade80]/30 bg-[#4ade80]/10 text-[#4ade80]">
              <Bot className="size-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold tracking-[-0.015em] text-white">
                Beelzebub AI Operations Orchestrator
              </h2>
              <p className="text-xs text-neutral-400">
                LangGraph workflow + deterministic Python optimizer + local Ollama (
                <code className="text-[#4ade80]">qwen2.5-coder:1.5b</code>)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {PRESET_PROMPTS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => {
                  triggerHaptic('light');
                  setMessage(preset.text);
                }}
                className="cursor-pointer rounded-full border border-white/[0.08] bg-white/[0.05] px-3 py-1.5 text-xs font-medium text-neutral-300 transition-colors duration-150 hover:border-[#4ade80]/40 hover:text-white"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <textarea
            rows={3}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Describe your operational objective, budget, or inventory question..."
            className="w-full rounded-2xl border border-white/[0.08] bg-[#0d0d0d] p-4 text-sm text-white placeholder-neutral-500 outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
          />

          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-4 text-xs text-neutral-300">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={createDraftPos}
                  onChange={(e) => setCreateDraftPos(e.target.checked)}
                  className="size-4 accent-[#4ade80]"
                />
                <span>Prepare draft POs for approval</span>
              </label>

              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={useLlm}
                  onChange={(e) => setUseLlm(e.target.checked)}
                  className="size-4 accent-[#4ade80]"
                />
                <Cpu className="size-3.5 text-[#4ade80]" />
                <span>Use local Ollama LLM (falls back safely if offline)</span>
              </label>
            </div>

            <motion.button
              whileHover={{ scale: 1.02 }}
              whileTap={{ scale: 0.97 }}
              transition={{ type: 'spring', stiffness: 420, damping: 30 }}
              type="submit"
              disabled={running}
              className="inline-flex cursor-pointer items-center gap-2 rounded-full bg-[#4ade80] px-5 py-2.5 text-sm font-semibold text-[#09120c] transition-colors duration-150 hover:bg-[#5ee890] disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Send className="size-4" />
              <span>{running ? 'Running LangGraph...' : 'Run Agent Workflow'}</span>
            </motion.button>
          </div>
        </form>
      </SpotlightCard>

      {running && (
        <div className="amicro-card flex items-center gap-3 rounded-3xl p-5 text-sm text-neutral-300">
          <div className="size-3 animate-pulse rounded-full bg-[#4ade80]" />
          <div>
            <div className="font-medium text-white">
              Beelzebub is analyzing inventory, comparing suppliers, and verifying constraints...
            </div>
            <div className="text-xs text-neutral-400">
              {useLlm
                ? 'Using local Ollama (qwen2.5-coder:1.5b) — first load on an 8 GB laptop can take 20–60 seconds.'
                : 'Running deterministic Python mode (instant).'}
            </div>
          </div>
        </div>
      )}

      {result && !running && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.24, ease: [0.16, 1, 0.3, 1] }}
          className="space-y-4"
        >
          <div className="amicro-card rounded-3xl p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] pb-4">
              <div className="flex items-center gap-2.5">
                <Sparkles className="size-4 text-[#4ade80]" />
                <span className="text-sm font-semibold text-white">
                  Workflow Result
                </span>
                <StatusBadge status={result.status} />
                <span className="rounded-full border border-white/[0.08] bg-white/[0.04] px-2.5 py-0.5 text-[11px] text-neutral-300">
                  {result.intent}
                </span>
              </div>

              {result.approval_requests.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    triggerHaptic('medium');
                    onOpenApprovals();
                  }}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#facc15]/40 bg-[#facc15]/15 px-3.5 py-1.5 text-xs font-semibold text-[#facc15] transition-colors duration-150 hover:bg-[#facc15]/25"
                >
                  <FileCheck2 className="size-3.5" />
                  <span>
                    Review {result.approval_requests.length} Pending Approval(s)
                  </span>
                </button>
              )}
            </div>

            {result.verification_notes.length > 0 && (
              <div className="mt-4 space-y-1.5">
                {result.verification_notes.map((note, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-2 rounded-xl border border-[#4ade80]/20 bg-[#4ade80]/5 px-3.5 py-2 text-xs text-[#a7f3d0]"
                  >
                    <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-[#4ade80]" />
                    <span>{note}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="amicro-stage mt-4 rounded-2xl p-5">
              <FormattedBriefing text={result.explanation} />
            </div>
          </div>

          {result.recommendation_plan && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <div className="amicro-card rounded-3xl p-5 lg:col-span-2">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-base font-semibold text-white">
                    Proposed Purchase Orders ({result.recommendation_plan.proposed_orders.length})
                  </h3>
                  <div className="text-xs text-neutral-400">
                    Allocated:{' '}
                    <span className="font-semibold text-[#4ade80]">
                      {Number(result.recommendation_plan.total_allocated).toLocaleString()}{' '}
                      {result.recommendation_plan.currency_code}
                    </span>{' '}
                    / {Number(result.recommendation_plan.budget).toLocaleString()}{' '}
                    {result.recommendation_plan.currency_code}
                  </div>
                </div>

                <div className="space-y-3">
                  {result.recommendation_plan.proposed_orders.map((po) => (
                    <div
                      key={po.supplier_id}
                      className="amicro-stage rounded-2xl p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-2.5">
                        <div>
                          <div className="text-sm font-semibold text-white">
                            {po.supplier_name}
                          </div>
                          <div className="text-xs text-neutral-400">
                            Max lead time: {po.max_lead_time_days} day(s)
                          </div>
                        </div>
                        <div className="text-right">
                          <div className="text-sm font-semibold text-[#4ade80]">
                            {Number(po.total_amount).toLocaleString()} {po.currency_code}
                          </div>
                          <div className="text-[11px] text-neutral-500">
                            incl. {Number(po.tax_amount).toLocaleString()} VAT
                          </div>
                        </div>
                      </div>

                      <div className="mt-2.5 space-y-1.5">
                        {po.lines.map((line) => (
                          <div
                            key={line.product_id}
                            className="flex flex-wrap items-center justify-between gap-2 text-xs"
                          >
                            <div className="flex items-center gap-2">
                              <span className="rounded bg-white/[0.07] px-1.5 py-0.5 font-mono text-[11px] text-neutral-300">
                                {line.sku}
                              </span>
                              <span className="text-neutral-200">{line.product_name}</span>
                              {line.is_out_of_stock && <StatusBadge status="OUT_OF_STOCK" />}
                            </div>
                            <div className="text-neutral-300">
                              {Number(line.quantity)} × {Number(line.unit_price).toFixed(2)} ={' '}
                              <span className="font-medium text-white">
                                {Number(line.line_total).toLocaleString()}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="amicro-card rounded-3xl p-5">
                <h3 className="mb-3 flex items-center gap-2 text-base font-semibold text-white">
                  <AlertTriangle className="size-4 text-[#facc15]" />
                  <span>Excluded Items ({result.recommendation_plan.excluded_items.length})</span>
                </h3>
                {result.recommendation_plan.excluded_items.length === 0 ? (
                  <p className="text-xs text-neutral-400">
                    All low-stock items fit within the budget and have active suppliers.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {result.recommendation_plan.excluded_items.map((exc) => (
                      <div
                        key={exc.product_id}
                        className="amicro-stage rounded-2xl p-3 text-xs"
                      >
                        <div className="font-semibold text-white">
                          {exc.product_name}{' '}
                          <span className="font-mono text-[11px] text-neutral-400">
                            ({exc.sku})
                          </span>
                        </div>
                        <div className="mt-1 text-neutral-400">{exc.reason}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </motion.div>
      )}
    </div>
  );
}
