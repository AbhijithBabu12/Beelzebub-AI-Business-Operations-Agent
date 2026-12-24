import { useState, type FormEvent, type KeyboardEvent } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  Check,
  CheckCircle2,
  Edit3,
  FileCheck2,
  Loader2,
  MessageSquarePlus,
  TrendingDown,
  Wallet,
} from 'lucide-react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import type {
  AgentRunResponse,
  PendingApprovalDetail,
  PurchaseOrderDetail,
} from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import { FormattedBriefing } from './FormattedBriefing';
import { MotionButton } from './MotionButton';
import SpecularButton from './reactbits/SpecularButton/SpecularButton';
import { StatusBadge } from './StatusBadge';

export interface AgentChatTurn {
  id: string;
  prompt: string;
  response: AgentRunResponse;
}

interface AgentConsoleProps {
  turns: AgentChatTurn[];
  threadId: string | null;
  currencyCode: string;
  purchasingBudget: string | null;
  purchaseOrders: PurchaseOrderDetail[];
  pendingApprovals: PendingApprovalDetail[];
  canEditBudget: boolean;
  onSaveBudget: (budget: string | null) => Promise<void>;
  availableModels: string[];
  selectedModel: string;
  onSelectModel: (model: string) => void;
  onNewThread: () => void;
  onStreamAgent: (
    payload: {
      message: string;
      create_draft_pos: boolean;
      use_llm: boolean;
      thread_id?: string | null;
      model_name?: string | null;
    },
    handlers: {
      onStatus: (step: string, label: string) => void;
      onToken: (tokenChunk: string) => void;
      onResult: (res: AgentRunResponse) => void;
    },
  ) => Promise<AgentRunResponse>;
  onOpenApprovals: () => void;
}

function OperationalPulse({ active, reduceMotion }: { active: boolean; reduceMotion: boolean }) {
  const bars = [
    { rest: 0.45, peak: 0.95, delay: 0 },
    { rest: 0.8, peak: 0.35, delay: 0.14 },
    { rest: 0.55, peak: 0.9, delay: 0.28 },
  ];
  return (
    <span className="inline-flex h-4 items-end gap-0.5" aria-hidden="true">
      {bars.map((bar, idx) => (
        <motion.span
          key={idx}
          className="w-0.5 origin-bottom rounded-full bg-[#4ade80]"
          style={{ height: '100%' }}
          animate={
            active && !reduceMotion
              ? { scaleY: [bar.rest, bar.peak, bar.rest], opacity: [0.65, 1, 0.65] }
              : { scaleY: bar.rest, opacity: 0.85 }
          }
          transition={
            active && !reduceMotion
              ? { duration: 0.85, repeat: Infinity, delay: bar.delay, ease: 'easeInOut' }
              : { duration: 0.2 }
          }
        />
      ))}
    </span>
  );
}

function buildSuggestedPrompts(currencyCode: string, purchasingBudget: string | null) {
  const hasSavedBudget = purchasingBudget !== null && Number(purchasingBudget) > 0;
  return [
    {
      label: 'What needs attention?',
      text: 'What should I do now? Check low stock, pending approvals, and overdue invoices.',
    },
    {
      label: hasSavedBudget
        ? `Reorder with ${currencyCode} ${Number(purchasingBudget).toLocaleString()} budget`
        : `Plan ${currencyCode} reorder`,
      text: hasSavedBudget
        ? 'Check inventory and recommend what to reorder within our saved purchasing budget, comparing supplier prices and delivery times.'
        : `I have ${currencyCode} 50,000 available for purchasing this month. Check inventory and recommend what to reorder based on supplier prices and delivery times.`,
    },
    {
      label: 'Overdue invoices',
      text: 'Check overdue customer invoices and summarize which payments need follow-up.',
    },
  ];
}

export function AgentConsole({
  turns,
  threadId,
  currencyCode,
  purchasingBudget,
  purchaseOrders,
  pendingApprovals,
  canEditBudget,
  onSaveBudget,
  availableModels,
  selectedModel,
  onSelectModel,
  onNewThread,
  onStreamAgent,
  onOpenApprovals,
}: AgentConsoleProps) {
  const reduceMotion = Boolean(useReducedMotion());
  const [message, setMessage] = useState('');
  const [createDraftPos, setCreateDraftPos] = useState(true);
  const [useLlm, setUseLlm] = useState(true);
  const [running, setRunning] = useState(false);
  const [liveStatus, setLiveStatus] = useState<string>('');
  const [liveTokens, setLiveTokens] = useState<string>('');
  const [editingBudget, setEditingBudget] = useState(false);
  const [budgetDraft, setBudgetDraft] = useState('');
  const [savingBudget, setSavingBudget] = useState(false);
  const suggestedPrompts = buildSuggestedPrompts(currencyCode, purchasingBudget);

  const handleSaveInlineBudget = async () => {
    setSavingBudget(true);
    try {
      await onSaveBudget(budgetDraft.trim() ? budgetDraft.trim() : null);
      setEditingBudget(false);
    } finally {
      setSavingBudget(false);
    }
  };

  const submitPrompt = async () => {
    if (!message.trim() || running) return;
    const promptText = message.trim();
    setRunning(true);
    setLiveStatus('Starting LangGraph workflow...');
    setLiveTokens('');
    triggerHaptic('medium');

    try {
      await onStreamAgent(
        {
          message: promptText,
          create_draft_pos: createDraftPos,
          use_llm: useLlm,
          thread_id: threadId,
          model_name: selectedModel || null,
        },
        {
          onStatus: (_step, label) => setLiveStatus(label),
          onToken: (chunk) => setLiveTokens((prev) => prev + chunk),
          onResult: () => {
            setRunning(false);
            setLiveStatus('');
            setLiveTokens('');
          },
        },
      );
      setMessage('');
      triggerHaptic('success');
    } catch {
      triggerHaptic('error');
    } finally {
      setRunning(false);
      setLiveStatus('');
      setLiveTokens('');
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await submitPrompt();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void submitPrompt();
    }
  };

  const orderedTurns = [...turns].reverse();

  return (
    <div className="space-y-6">
      <div className="amicro-card rounded-3xl p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="amicro-stage flex size-10 shrink-0 items-center justify-center rounded-2xl border border-[#4ade80]/30">
              <OperationalPulse active={running} reduceMotion={reduceMotion} />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-semibold tracking-[-0.015em] text-white">
                  Beelzebub Operations
                </h2>
                {threadId && (
                  <span className="rounded-full border border-white/[0.08] bg-white/[0.05] px-2 py-0.5 font-mono text-[10px] text-neutral-400">
                    thread: {threadId.slice(0, 12)}
                  </span>
                )}
              </div>
              <p className="text-xs text-neutral-400">
                Inventory monitoring, supplier comparisons, reorder plans & invoice follow-ups.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {suggestedPrompts.map((preset) => (
              <motion.button
                key={preset.label}
                type="button"
                whileHover={reduceMotion ? undefined : { y: -1 }}
                whileTap={reduceMotion ? undefined : { scale: 0.96 }}
                transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                onClick={() => {
                  triggerHaptic('light');
                  setMessage(preset.text);
                }}
                className="beelzebub-focus cursor-pointer rounded-full border border-white/[0.08] bg-white/[0.05] px-3 py-1.5 text-xs font-medium text-neutral-300 transition-[color,border-color,background-color] duration-150 hover:border-[#4ade80]/40 hover:bg-white/[0.09] hover:text-white"
              >
                {preset.label}
              </motion.button>
            ))}
            {turns.length > 0 && (
              <MotionButton
                type="button"
                variant="warning"
                size="xs"
                icon={<MessageSquarePlus className="size-3.5" />}
                onClick={() => {
                  triggerHaptic('light');
                  onNewThread();
                  setMessage('');
                }}
              >
                New Thread
              </MotionButton>
            )}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-3">
          <div>
            <div className="mb-1.5 flex items-center justify-between text-[11px] text-neutral-400">
              <label htmlFor="agent-prompt" className="font-medium uppercase tracking-wider">
                Operational Prompt / Question
              </label>
              <span>Press Enter to send · Shift+Enter for new line</span>
            </div>
            <textarea
              id="agent-prompt"
              rows={3}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={`Ask about low stock, reorder budgets (e.g. ${currencyCode} 10,000), supplier lead times, or overdue invoices...`}
              className="w-full resize-none rounded-2xl border border-white/[0.08] bg-[#0d0d0d] p-4 text-sm text-white placeholder-neutral-500 outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
            />
          </div>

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
                <span>Local Ollama</span>
              </label>

              {useLlm && availableModels.length > 0 && (
                <select
                  value={selectedModel}
                  onChange={(e) => {
                    triggerHaptic('light');
                    onSelectModel(e.target.value);
                  }}
                  aria-label="Local Ollama model"
                  className="rounded-full border border-white/[0.1] bg-[#0d0d0d] px-3 py-1 text-xs text-[#4ade80] outline-none focus:border-[#4ade80]/60"
                >
                  {availableModels.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              )}

              <div className="flex items-center gap-2 rounded-full border border-white/[0.08] bg-[#0d0d0d] px-3 py-1">
                <Wallet className="size-3.5 shrink-0 text-[#4ade80]" />
                {editingBudget ? (
                  <div className="flex items-center gap-1.5">
                    <span className="text-[11px] text-neutral-400">{currencyCode}</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={budgetDraft}
                      onChange={(e) => setBudgetDraft(e.target.value)}
                      placeholder="Amount"
                      className="w-24 bg-transparent text-xs text-white placeholder-neutral-500 outline-none"
                    />
                    <button
                      type="button"
                      disabled={savingBudget}
                      onClick={() => void handleSaveInlineBudget()}
                      className="cursor-pointer rounded-full bg-[#4ade80]/20 px-2 py-0.5 text-[11px] font-semibold text-[#4ade80] hover:bg-[#4ade80]/30"
                    >
                      {savingBudget ? '...' : <Check className="size-3" />}
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingBudget(false)}
                      className="cursor-pointer text-[11px] text-neutral-400 hover:text-white"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-1.5">
                    <span className="text-neutral-400">Company budget:</span>
                    <span className="font-mono font-semibold text-white">
                      {purchasingBudget !== null
                        ? `${currencyCode} ${Number(purchasingBudget).toLocaleString()}`
                        : 'Not set'}
                    </span>
                    {canEditBudget && (
                      <button
                        type="button"
                        onClick={() => {
                          triggerHaptic('light');
                          setBudgetDraft(
                            purchasingBudget !== null ? String(Number(purchasingBudget)) : '',
                          );
                          setEditingBudget(true);
                        }}
                        title="Edit saved purchasing budget"
                        className="cursor-pointer rounded-full p-0.5 text-neutral-400 transition-colors hover:text-[#4ade80]"
                      >
                        <Edit3 className="size-3" />
                      </button>
                    )}
                  </div>
                )}
              </div>
            </div>

            <SpecularButton
              type="submit"
              size="sm"
              radius={999}
              tint="#0f291a"
              tintOpacity={0.82}
              textColor="#ecfdf5"
              lineColor="#4ade80"
              baseColor="#244732"
              intensity={1.15}
              idleIntensity={0.45}
              autoAnimate={!reduceMotion && running}
              followMouse={false}
              disabled={!message.trim() || running}
              className="text-xs font-semibold sm:text-sm"
            >
              <AnimatePresence mode="wait" initial={false}>
                {running ? (
                  <motion.span
                    key="running-icon"
                    initial={{ opacity: 0, scale: 0.85 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.85 }}
                    transition={{ duration: 0.14, ease: [0.16, 1, 0.3, 1] }}
                    className="inline-flex items-center"
                  >
                    <Loader2 className="size-4 animate-spin text-[#4ade80]" />
                  </motion.span>
                ) : (
                  <motion.span
                    key="idle-icon"
                    initial={{ opacity: 0, scale: 0.85 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.85 }}
                    transition={{ duration: 0.14, ease: [0.16, 1, 0.3, 1] }}
                    className="inline-flex items-center"
                  >
                    <ArrowUpRight className="size-4 text-[#4ade80]" />
                  </motion.span>
                )}
              </AnimatePresence>
              <span>{running ? 'Running...' : 'Run Workflow'}</span>
            </SpecularButton>
          </div>
        </form>
      </div>

      {running && (
        <div className="amicro-card space-y-3 rounded-3xl p-5">
          <div className="flex items-center gap-3 text-sm">
            <div className="size-3 animate-pulse rounded-full bg-[#4ade80]" />
            <span className="font-medium text-white">
              {liveStatus || 'Running workflow...'}
            </span>
          </div>
          {liveTokens && (
            <div className="amicro-stage rounded-2xl p-4">
              <FormattedBriefing text={liveTokens} />
            </div>
          )}
        </div>
      )}

      {orderedTurns.map((turn, idx) => {
        const isNewest = idx === 0;
        const res = turn.response;
        const pendingIds = new Set(pendingApprovals.map((a) => a.id));
        const livePendingCount = res.approval_requests.filter((req) =>
          pendingIds.has(req.id),
        ).length;
        const linkedPos = res.created_purchase_orders
          .map((created) => purchaseOrders.find((po) => po.id === created.id))
          .filter((po): po is PurchaseOrderDetail => Boolean(po));

        let liveStatus = res.status;
        if (linkedPos.length > 0) {
          if (livePendingCount > 0) {
            liveStatus = 'WAITING_FOR_APPROVAL';
          } else if (linkedPos.every((po) => po.status === 'RECORDED')) {
            liveStatus = 'RECORDED';
          } else if (linkedPos.every((po) => po.status === 'APPROVED')) {
            liveStatus = 'APPROVED';
          } else if (linkedPos.every((po) => po.status === 'REJECTED')) {
            liveStatus = 'REJECTED';
          } else if (linkedPos.some((po) => po.status === 'REQUIRES_REVIEW')) {
            liveStatus = 'REQUIRES_REVIEW';
          }
        }

        return (
          <motion.div
            key={turn.id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="space-y-4"
          >
            <div className="amicro-card rounded-3xl p-6">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-white/[0.06] bg-white/[0.03] px-4 py-2.5 text-xs text-neutral-300">
                <div>
                  <span className="font-semibold text-white">You:</span> {turn.prompt}
                </div>
                {isNewest && (
                  <span className="rounded-full bg-[#4ade80]/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-[#4ade80]">
                    Latest
                  </span>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] pb-3.5">
                <div className="flex flex-wrap items-center gap-2">
                  <img
                    src="/beelzebub-logo.png"
                    alt="Beelzebub"
                    className="h-5 w-auto object-contain"
                  />
                  <span className="text-sm font-semibold text-white">Beelzebub</span>
                  <StatusBadge status={liveStatus} />
                  <span className="rounded-full border border-white/[0.08] bg-white/[0.04] px-2.5 py-0.5 text-[11px] text-neutral-400">
                    {res.intent.replace(/_/g, ' ')} · {res.model_used}
                  </span>
                </div>

                {livePendingCount > 0 ? (
                  <MotionButton
                    type="button"
                    variant="warning"
                    size="xs"
                    icon={<FileCheck2 className="size-3.5" />}
                    onClick={() => {
                      triggerHaptic('medium');
                      onOpenApprovals();
                    }}
                  >
                    Review {livePendingCount} Pending Approval(s)
                  </MotionButton>
                ) : liveStatus === 'APPROVED' ? (
                  <MotionButton
                    type="button"
                    variant="primary"
                    size="xs"
                    icon={<CheckCircle2 className="size-3.5" />}
                    onClick={() => {
                      triggerHaptic('light');
                      onOpenApprovals();
                    }}
                  >
                    Approved · Execute in Approvals & POs
                  </MotionButton>
                ) : liveStatus === 'RECORDED' ? (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-[#4ade80]/30 bg-[#4ade80]/10 px-3 py-1 text-xs font-medium text-[#4ade80]">
                    <CheckCircle2 className="size-3.5" />
                    Executed & Stock Received
                  </span>
                ) : liveStatus === 'REQUIRES_REVIEW' ? (
                  <MotionButton
                    type="button"
                    variant="warning"
                    size="xs"
                    icon={<FileCheck2 className="size-3.5" />}
                    onClick={() => {
                      triggerHaptic('light');
                      onOpenApprovals();
                    }}
                  >
                    Resubmit in Approvals & POs
                  </MotionButton>
                ) : null}
              </div>

              {res.demand_warnings.length > 0 && (
                <div className="mt-3 space-y-1.5">
                  {res.demand_warnings.map((warn, wIdx) => (
                    <div
                      key={wIdx}
                      className="flex items-start gap-2 rounded-xl border border-[#facc15]/25 bg-[#facc15]/10 px-3.5 py-2 text-xs text-[#fef08a]"
                    >
                      <TrendingDown className="mt-0.5 size-3.5 shrink-0 text-[#facc15]" />
                      <span>Demand forecast: {warn}</span>
                    </div>
                  ))}
                </div>
              )}

              {res.verification_notes.length > 0 && (
                <div className="mt-3 space-y-1.5">
                  {res.verification_notes.map((note, nIdx) => (
                    <div
                      key={nIdx}
                      className="flex items-start gap-2 rounded-xl border border-[#4ade80]/20 bg-[#4ade80]/5 px-3.5 py-2 text-xs text-[#a7f3d0]"
                    >
                      <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-[#4ade80]" />
                      <span>{note}</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="amicro-stage mt-4 rounded-2xl p-5">
                <FormattedBriefing text={res.explanation} />
              </div>
            </div>

            {isNewest && res.recommendation_plan && (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <div className="amicro-card rounded-3xl p-5 lg:col-span-2">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-base font-semibold text-white">
                      Proposed Purchase Orders ({res.recommendation_plan.proposed_orders.length})
                    </h3>
                    <div className="text-xs text-neutral-400">
                      Allocated:{' '}
                      <span className="font-semibold text-[#4ade80]">
                        {Number(res.recommendation_plan.total_allocated).toLocaleString()}{' '}
                        {res.recommendation_plan.currency_code}
                      </span>{' '}
                      /{' '}
                      {Number(res.recommendation_plan.budget).toLocaleString()}{' '}
                      {res.recommendation_plan.currency_code}
                    </div>
                  </div>

                  {res.recommendation_plan.proposed_orders.length === 0 ? (
                    <div className="amicro-stage rounded-2xl p-4 text-xs text-neutral-400">
                      No purchase orders could be built yet (check Excluded Items on the right for missing suppliers or budget limits).
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {res.recommendation_plan.proposed_orders.map((po) => (
                        <div key={po.supplier_id} className="amicro-stage rounded-2xl p-4">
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
                                  {line.is_out_of_stock && (
                                    <StatusBadge status="OUT_OF_STOCK" />
                                  )}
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
                  )}
                </div>

                <div className="amicro-card rounded-3xl p-5">
                  <h3 className="mb-3 flex items-center gap-2 text-base font-semibold text-white">
                    <AlertTriangle className="size-4 text-[#facc15]" />
                    <span>
                      Excluded Items ({res.recommendation_plan.excluded_items.length})
                    </span>
                  </h3>
                  {res.recommendation_plan.excluded_items.length === 0 ? (
                    <p className="text-xs text-neutral-400">
                      All low-stock items fit within the budget and have active suppliers.
                    </p>
                  ) : (
                    <div className="space-y-2.5">
                      {res.recommendation_plan.excluded_items.map((exc) => (
                        <div key={exc.product_id} className="amicro-stage rounded-2xl p-3 text-xs">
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
        );
      })}
    </div>
  );
}
