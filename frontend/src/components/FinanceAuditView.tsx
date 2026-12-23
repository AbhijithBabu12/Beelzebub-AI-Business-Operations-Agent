import { useState, type FormEvent } from 'react';
import { CreditCard, History, Receipt, ScrollText } from 'lucide-react';
import { motion } from 'motion/react';
import {
  api,
  type AuditLogEntry,
  type InvoiceSummary,
  type WorkflowSummary,
} from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import { StatusBadge } from './StatusBadge';

interface FinanceAuditViewProps {
  mode: 'finance' | 'history';
  token: string;
  businessId: string;
  overdueInvoices: InvoiceSummary[];
  workflows: WorkflowSummary[];
  auditLogs: AuditLogEntry[];
  onRefresh: () => Promise<void>;
  onToast: (kind: 'success' | 'error', text: string) => void;
}

export function FinanceAuditView({
  mode,
  token,
  businessId,
  overdueInvoices,
  workflows,
  auditLogs,
  onRefresh,
  onToast,
}: FinanceAuditViewProps) {
  const [payingInvoiceId, setPayingInvoiceId] = useState<string | null>(null);
  const [paymentAmount, setPaymentAmount] = useState('');
  const [paymentRef, setPaymentRef] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handlePay = async (e: FormEvent, inv: InvoiceSummary) => {
    e.preventDefault();
    setSubmitting(true);
    triggerHaptic('medium');
    try {
      await api.recordInvoicePayment(token, businessId, inv.invoice_id, {
        amount: paymentAmount || inv.outstanding_balance,
        payment_date: new Date().toISOString().slice(0, 10),
        reference: paymentRef || undefined,
      });
      triggerHaptic('success');
      onToast('success', `Recorded payment against ${inv.invoice_number}`);
      setPayingInvoiceId(null);
      setPaymentAmount('');
      setPaymentRef('');
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Payment failed');
    } finally {
      setSubmitting(false);
    }
  };

  if (mode === 'finance') {
    return (
      <div className="amicro-card rounded-3xl p-6">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Receipt className="size-5 text-rose-400" />
            <h2 className="text-lg font-semibold tracking-[-0.015em] text-white">
              Overdue Customer Invoices ({overdueInvoices.length})
            </h2>
          </div>
          <span className="text-xs text-neutral-400">
            Evaluated in business-local timezone (Asia/Dubai)
          </span>
        </div>

        {overdueInvoices.length === 0 ? (
          <div className="amicro-stage rounded-2xl p-6 text-center text-sm text-[#4ade80]">
            All active customer invoices are current or settled.
          </div>
        ) : (
          <div className="space-y-3">
            {overdueInvoices.map((inv) => (
              <div key={inv.invoice_id} className="amicro-stage rounded-2xl p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-semibold text-white">
                        {inv.invoice_number}
                      </span>
                      <StatusBadge status={inv.status} />
                      <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-medium text-rose-300">
                        {inv.days_overdue}d overdue
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-neutral-400">
                      {inv.customer_name} · Due {inv.due_date}
                    </div>
                  </div>

                  <div className="flex items-center gap-4">
                    <div className="text-right">
                      <div className="text-sm font-semibold text-white">
                        {Number(inv.outstanding_balance).toLocaleString()} {inv.currency_code}
                      </div>
                      <div className="text-[11px] text-neutral-500">
                        Paid {Number(inv.paid_amount).toLocaleString()} of{' '}
                        {Number(inv.total_amount).toLocaleString()}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => {
                        triggerHaptic('light');
                        setPayingInvoiceId(
                          payingInvoiceId === inv.invoice_id ? null : inv.invoice_id,
                        );
                        setPaymentAmount(inv.outstanding_balance);
                      }}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-white/[0.1] bg-white/[0.06] px-3.5 py-1.5 text-xs font-medium text-white transition-colors duration-150 hover:border-[#4ade80]/50"
                    >
                      <CreditCard className="size-3.5 text-[#4ade80]" />
                      <span>Record Payment</span>
                    </button>
                  </div>
                </div>

                {payingInvoiceId === inv.invoice_id && (
                  <form
                    onSubmit={(e) => handlePay(e, inv)}
                    className="mt-3 flex flex-wrap items-center gap-2 border-t border-white/[0.06] pt-3 text-xs"
                  >
                    <input
                      type="number"
                      step="0.01"
                      required
                      value={paymentAmount}
                      onChange={(e) => setPaymentAmount(e.target.value)}
                      className="w-36 rounded-xl border border-white/[0.08] bg-[#121212] px-3 py-1.5 text-white outline-none focus:border-[#4ade80]/60"
                    />
                    <input
                      type="text"
                      value={paymentRef}
                      onChange={(e) => setPaymentRef(e.target.value)}
                      placeholder="Bank transfer ref (optional)"
                      className="min-w-48 flex-1 rounded-xl border border-white/[0.08] bg-[#121212] px-3 py-1.5 text-white outline-none focus:border-[#4ade80]/60"
                    />
                    <motion.button
                      whileTap={{ scale: 0.96 }}
                      type="submit"
                      disabled={submitting}
                      className="cursor-pointer rounded-xl bg-[#4ade80] px-4 py-1.5 font-semibold text-[#09120c] hover:bg-[#5ee890] disabled:opacity-60"
                    >
                      {submitting ? 'Saving...' : 'Confirm'}
                    </motion.button>
                  </form>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div className="amicro-card rounded-3xl p-6">
        <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold tracking-[-0.015em] text-white">
          <History className="size-5 text-[#4ade80]" />
          <span>Agent Workflows ({workflows.length})</span>
        </h2>

        {workflows.length === 0 ? (
          <p className="text-xs text-neutral-400">No workflows recorded yet.</p>
        ) : (
          <div className="space-y-3">
            {workflows.map((wf) => (
              <div key={wf.id} className="amicro-stage rounded-2xl p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <StatusBadge status={wf.status} />
                  <span className="text-neutral-500">
                    {wf.events_count} events · {new Date(wf.started_at).toLocaleString()}
                  </span>
                </div>
                <p className="mt-2 line-clamp-2 text-neutral-200">{wf.user_request}</p>
                {wf.current_step && (
                  <div className="mt-1 font-mono text-[11px] text-neutral-500">
                    step: {wf.current_step}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="amicro-card rounded-3xl p-6">
        <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold tracking-[-0.015em] text-white">
          <ScrollText className="size-5 text-[#facc15]" />
          <span>Audit Trail ({auditLogs.length})</span>
        </h2>

        {auditLogs.length === 0 ? (
          <p className="text-xs text-neutral-400">No audit records yet.</p>
        ) : (
          <div className="max-h-[540px] space-y-2.5 overflow-y-auto pr-1">
            {auditLogs.map((log) => (
              <div key={log.id} className="amicro-stage rounded-2xl p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-white">{log.action}</span>
                  <span className="rounded-full bg-white/[0.06] px-2 py-0.5 text-[10px] text-neutral-400">
                    {log.actor_type}
                  </span>
                </div>
                <div className="mt-1 flex items-center justify-between text-[11px] text-neutral-500">
                  <span>
                    {log.entity_type} · {log.entity_id.slice(0, 8)}
                  </span>
                  <span>{new Date(log.created_at).toLocaleString()}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
