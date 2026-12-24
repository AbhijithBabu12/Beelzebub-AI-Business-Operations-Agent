import { useState, type FormEvent } from 'react';
import { CreditCard, History, Plus, Receipt, ScrollText, UserPlus } from 'lucide-react';
import { AnimatePresence, motion } from 'motion/react';
import {
  api,
  type AuditLogEntry,
  type Customer,
  type InvoiceSummary,
  type WorkflowSummary,
} from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import { ModalShell } from './ModalShell';
import { MotionButton } from './MotionButton';
import { StatusBadge } from './StatusBadge';

interface FinanceAuditViewProps {
  mode: 'finance' | 'history';
  token: string;
  businessId: string;
  invoices: InvoiceSummary[];
  customers: Customer[];
  workflows: WorkflowSummary[];
  auditLogs: AuditLogEntry[];
  onRefresh: () => Promise<void>;
  onToast: (kind: 'success' | 'error', text: string) => void;
}

export function FinanceAuditView({
  mode,
  token,
  businessId,
  invoices,
  customers,
  workflows,
  auditLogs,
  onRefresh,
  onToast,
}: FinanceAuditViewProps) {
  const [payingInvoiceId, setPayingInvoiceId] = useState<string | null>(null);
  const [paymentAmount, setPaymentAmount] = useState('');
  const [paymentRef, setPaymentRef] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [filterMode, setFilterMode] = useState<'all' | 'overdue'>('all');

  const [modal, setModal] = useState<'customer' | 'invoice' | null>(null);
  const [custCode, setCustCode] = useState('');
  const [custName, setCustName] = useState('');
  const [custEmail, setCustEmail] = useState('');

  const [invCustomerId, setInvCustomerId] = useState(customers[0]?.id ?? '');
  const [invNumber, setInvNumber] = useState('');
  const [invDate, setInvDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [invDueDate, setInvDueDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [invTotal, setInvTotal] = useState('1500.00');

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

  const handleSaveModal = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    triggerHaptic('medium');
    try {
      if (modal === 'customer') {
        await api.createCustomer(token, businessId, {
          customer_code: custCode,
          name: custName,
          email: custEmail || undefined,
        });
        onToast('success', `Added customer ${custName}`);
      } else if (modal === 'invoice') {
        await api.createInvoice(token, businessId, {
          customer_id: invCustomerId || customers[0]?.id,
          invoice_number: invNumber,
          invoice_date: invDate,
          due_date: invDueDate,
          total_amount: invTotal,
        });
        onToast('success', `Created invoice ${invNumber}`);
      }
      triggerHaptic('success');
      setModal(null);
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Save failed');
    } finally {
      setSubmitting(false);
    }
  };

  if (mode === 'finance') {
    const displayed =
      filterMode === 'overdue' ? invoices.filter((i) => i.is_overdue) : invoices;

    return (
      <div className="space-y-4">
        <div className="amicro-card rounded-3xl p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Receipt className="size-5 text-rose-400" />
              <h2 className="text-lg font-semibold tracking-[-0.015em] text-white">
                Customer Invoices ({displayed.length})
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex rounded-full border border-white/5 bg-[#181818] p-1 text-xs">
                {(['all', 'overdue'] as const).map((m) => {
                  const active = filterMode === m;
                  return (
                    <motion.button
                      key={m}
                      type="button"
                      whileTap={{ scale: 0.96 }}
                      transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                      onClick={() => {
                        triggerHaptic('light');
                        setFilterMode(m);
                      }}
                      className={`beelzebub-focus relative cursor-pointer rounded-full px-3 py-1 font-medium transition-colors duration-150 ${
                        active ? 'text-white' : 'text-neutral-400 hover:text-white'
                      }`}
                    >
                      {active && (
                        <motion.span
                          layoutId="invoice-filter-pill"
                          transition={{ type: 'spring', stiffness: 450, damping: 34 }}
                          className="absolute inset-0 rounded-full bg-[#2a2a2a] shadow-sm"
                        />
                      )}
                      <span className="relative z-10">
                        {m === 'all' ? 'All Invoices' : 'Overdue Only'}
                      </span>
                    </motion.button>
                  );
                })}
              </div>

              <MotionButton
                type="button"
                variant="secondary"
                size="xs"
                icon={<UserPlus className="size-3.5 text-[#4ade80]" />}
                onClick={() => {
                  triggerHaptic('light');
                  setCustCode('');
                  setCustName('');
                  setCustEmail('');
                  setModal('customer');
                }}
              >
                Add Customer
              </MotionButton>

              <MotionButton
                type="button"
                variant="primary"
                size="xs"
                icon={<Plus className="size-3.5" />}
                onClick={() => {
                  triggerHaptic('light');
                  setInvCustomerId(customers[0]?.id ?? '');
                  setInvNumber(
                    `INV-${new Date().getFullYear()}-${String(invoices.length + 1).padStart(4, '0')}`,
                  );
                  setModal('invoice');
                }}
              >
                Create Invoice
              </MotionButton>
            </div>
          </div>

          {displayed.length === 0 ? (
            <div className="amicro-stage rounded-2xl p-6 text-center text-sm text-[#4ade80]">
              No matching invoices.
            </div>
          ) : (
            <div className="space-y-3">
              {displayed.map((inv) => {
                const canPay =
                  inv.status !== 'CANCELLED' && Number(inv.outstanding_balance) > 0;
                return (
                  <div key={inv.invoice_id} className="amicro-stage rounded-2xl p-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm font-semibold text-white">
                            {inv.invoice_number}
                          </span>
                          <StatusBadge status={inv.status} />
                          {inv.is_overdue && (
                            <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-medium text-rose-300">
                              {inv.days_overdue}d overdue
                            </span>
                          )}
                        </div>
                        <div className="mt-1 text-xs text-neutral-400">
                          {inv.customer_name} · Issued {inv.invoice_date} · Due {inv.due_date}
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

                        {canPay && (
                          <MotionButton
                            type="button"
                            variant="secondary"
                            size="xs"
                            icon={<CreditCard className="size-3.5 text-[#4ade80]" />}
                            onClick={() => {
                              triggerHaptic('light');
                              setPayingInvoiceId(
                                payingInvoiceId === inv.invoice_id ? null : inv.invoice_id,
                              );
                              setPaymentAmount(inv.outstanding_balance);
                            }}
                          >
                            Record Payment
                          </MotionButton>
                        )}
                      </div>
                    </div>

                    <AnimatePresence initial={false}>
                      {payingInvoiceId === inv.invoice_id && (
                        <motion.form
                          key="pay-drawer"
                          initial={{ opacity: 0, y: -4 }}
                          animate={{ opacity: 1, y: 0 }}
                          exit={{ opacity: 0, y: -4 }}
                          transition={{ duration: 0.16, ease: [0.16, 1, 0.3, 1] }}
                          onSubmit={(e) => handlePay(e, inv)}
                          className="mt-3 flex flex-wrap items-end gap-2 border-t border-white/[0.06] pt-3 text-xs"
                        >
                          <div>
                            <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                              Payment Amount ({inv.currency_code})
                            </label>
                            <input
                              type="number"
                              step="0.01"
                              required
                              value={paymentAmount}
                              onChange={(e) => setPaymentAmount(e.target.value)}
                              className="w-36 rounded-xl border border-white/[0.08] bg-[#121212] px-3 py-1.5 text-white outline-none focus:border-[#4ade80]/60"
                            />
                          </div>
                          <div className="min-w-48 flex-1">
                            <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                              Transfer Reference (Optional)
                            </label>
                            <input
                              type="text"
                              value={paymentRef}
                              onChange={(e) => setPaymentRef(e.target.value)}
                              placeholder="e.g. WT-AED-204"
                              className="w-full rounded-xl border border-white/[0.08] bg-[#121212] px-3 py-1.5 text-white outline-none focus:border-[#4ade80]/60"
                            />
                          </div>
                          <MotionButton
                            type="submit"
                            variant="primary"
                            size="xs"
                            status={submitting ? 'loading' : 'idle'}
                            className="rounded-xl px-4 py-2"
                          >
                            {submitting ? 'Saving...' : 'Confirm'}
                          </MotionButton>
                        </motion.form>
                      )}
                    </AnimatePresence>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <ModalShell
          open={modal !== null}
          onClose={() => setModal(null)}
          title={modal === 'customer' ? 'Add Customer' : 'Create Customer Invoice'}
        >
          <form onSubmit={handleSaveModal} className="space-y-3 text-xs">
            {modal === 'customer' ? (
              <>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Customer Code
                  </label>
                  <input
                    type="text"
                    required
                    value={custCode}
                    onChange={(e) => setCustCode(e.target.value)}
                    placeholder="e.g. RET-003"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Customer Company Name
                  </label>
                  <input
                    type="text"
                    required
                    value={custName}
                    onChange={(e) => setCustName(e.target.value)}
                    placeholder="e.g. Marina Mobile Trading"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Billing Email (Optional)
                  </label>
                  <input
                    type="email"
                    value={custEmail}
                    onChange={(e) => setCustEmail(e.target.value)}
                    placeholder="accounts@customer.com"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              </>
            ) : (
              <>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Customer
                  </label>
                  <select
                    value={invCustomerId}
                    onChange={(e) => setInvCustomerId(e.target.value)}
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  >
                    {customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.customer_code})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Invoice Number
                  </label>
                  <input
                    type="text"
                    required
                    value={invNumber}
                    onChange={(e) => setInvNumber(e.target.value)}
                    placeholder="e.g. INV-2026-0105"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                      Invoice Issue Date
                    </label>
                    <input
                      type="date"
                      required
                      value={invDate}
                      onChange={(e) => setInvDate(e.target.value)}
                      className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                      Payment Due Date
                    </label>
                    <input
                      type="date"
                      required
                      value={invDueDate}
                      onChange={(e) => setInvDueDate(e.target.value)}
                      className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                    />
                  </div>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Total Invoice Amount
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    required
                    value={invTotal}
                    onChange={(e) => setInvTotal(e.target.value)}
                    placeholder="e.g. 1500.00"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              </>
            )}
            <MotionButton
              type="submit"
              variant="primary"
              status={submitting ? 'loading' : 'idle'}
              className="w-full rounded-xl"
            >
              {submitting ? 'Saving...' : 'Save'}
            </MotionButton>
          </form>
        </ModalShell>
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
                <div className="mt-1 flex flex-wrap gap-3 font-mono text-[11px] text-neutral-500">
                  {wf.current_step && <span>step: {wf.current_step}</span>}
                  {wf.thread_id && <span>thread: {wf.thread_id.slice(0, 12)}</span>}
                </div>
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
