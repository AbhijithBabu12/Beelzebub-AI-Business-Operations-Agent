import { useState, type FormEvent } from 'react';
import {
  ArrowUpRight,
  Check,
  Copy,
  Edit3,
  FileCheck2,
  PackageCheck,
  ShieldAlert,
  X,
} from 'lucide-react';
import { AnimatePresence, motion } from 'motion/react';
import {
  api,
  type PendingApprovalDetail,
  type PurchaseOrderDetail,
} from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import { ModalShell } from './ModalShell';
import { MotionButton } from './MotionButton';
import { StatusBadge } from './StatusBadge';

interface ApprovalsViewProps {
  token: string;
  businessId: string;
  userRole: string;
  defaultLocationId: string | null;
  pendingApprovals: PendingApprovalDetail[];
  purchaseOrders: PurchaseOrderDetail[];
  onRefresh: () => Promise<void>;
  onToast: (kind: 'success' | 'error', text: string) => void;
}

const APPROVER_ROLES = new Set(['OWNER', 'ADMIN', 'MANAGER']);

export function ApprovalsView({
  token,
  businessId,
  userRole,
  defaultLocationId,
  pendingApprovals,
  purchaseOrders,
  onRefresh,
  onToast,
}: ApprovalsViewProps) {
  const [commentsById, setCommentsById] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [copiedHashId, setCopiedHashId] = useState<string | null>(null);

  const [editingPo, setEditingPo] = useState<PurchaseOrderDetail | null>(null);
  const [editQuantities, setEditQuantities] = useState<Record<string, string>>({});
  const [editNotes, setEditNotes] = useState('');

  const canApprove = APPROVER_ROLES.has(userRole);

  const handleDecide = async (
    req: PendingApprovalDetail,
    decision: 'APPROVED' | 'REJECTED',
  ) => {
    setBusyId(req.id);
    triggerHaptic('medium');
    try {
      await api.decideApproval(
        token,
        businessId,
        req.id,
        decision,
        commentsById[req.id] || undefined,
      );
      triggerHaptic('success');
      onToast('success', `${req.po_number} ${decision.toLowerCase()}.`);
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Approval action failed');
    } finally {
      setBusyId(null);
    }
  };

  const handleExecute = async (po: PurchaseOrderDetail) => {
    setBusyId(po.id);
    triggerHaptic('medium');
    try {
      await api.executePurchaseOrder(
        token,
        businessId,
        po.id,
        defaultLocationId,
        Boolean(defaultLocationId),
      );
      triggerHaptic('success');
      onToast('success', `${po.po_number} executed and stock received.`);
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Execution failed');
    } finally {
      setBusyId(null);
    }
  };

  const handleResubmit = async (po: PurchaseOrderDetail) => {
    setBusyId(po.id);
    triggerHaptic('medium');
    try {
      await api.submitPurchaseOrder(token, businessId, po.id);
      triggerHaptic('success');
      onToast('success', `Submitted ${po.po_number} v${po.version} for approval.`);
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Submit failed');
    } finally {
      setBusyId(null);
    }
  };

  const openEditPo = (po: PurchaseOrderDetail) => {
    const initial: Record<string, string> = {};
    for (const item of po.items) {
      initial[item.product_id] = item.quantity;
    }
    setEditQuantities(initial);
    setEditNotes(po.notes ?? '');
    setEditingPo(po);
  };

  const handleSaveEditPo = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingPo) return;
    setBusyId(editingPo.id);
    triggerHaptic('medium');
    try {
      await api.updatePurchaseOrder(token, businessId, editingPo.id, {
        items: editingPo.items.map((item) => ({
          product_id: item.product_id,
          quantity: editQuantities[item.product_id] || item.quantity,
          unit_price: item.unit_price,
          tax_rate: '0.0500',
        })),
        notes: editNotes || undefined,
      });
      triggerHaptic('success');
      onToast(
        'success',
        `Updated ${editingPo.po_number} to v${editingPo.version + 1} (re-submit required).`,
      );
      setEditingPo(null);
      await onRefresh();
    } catch (err) {
      triggerHaptic('error');
      onToast('error', err instanceof Error ? err.message : 'Failed to edit PO');
    } finally {
      setBusyId(null);
    }
  };

  const copyHash = async (req: PendingApprovalDetail) => {
    try {
      await navigator.clipboard.writeText(req.content_hash);
      setCopiedHashId(req.id);
      triggerHaptic('success');
      onToast('success', 'Copied version-locked SHA-256 content hash');
      setTimeout(() => setCopiedHashId(null), 1500);
    } catch {
      triggerHaptic('error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <FileCheck2 className="size-5 text-[#facc15]" />
            <h2 className="text-lg font-semibold tracking-[-0.015em] text-white">
              Human Approval Queue ({pendingApprovals.length})
            </h2>
          </div>

          {!canApprove && (
            <div className="inline-flex items-center gap-2 rounded-full border border-[#facc15]/30 bg-[#facc15]/10 px-3 py-1 text-xs text-[#facc15]">
              <ShieldAlert className="size-3.5" />
              <span>Signed in as {userRole} — MANAGER or OWNER required to decide</span>
            </div>
          )}
        </div>

        {pendingApprovals.length === 0 ? (
          <div className="amicro-card rounded-3xl p-8 text-center text-sm text-neutral-400">
            No purchase orders are currently waiting for approval. Run the AI Operations Agent to prepare new drafts.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {pendingApprovals.map((req) => (
              <div key={req.id} className="amicro-card rounded-3xl p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-base font-semibold text-white">
                        {req.po_number}
                      </span>
                      <span className="rounded-full bg-white/[0.07] px-2 py-0.5 text-[11px] text-neutral-300">
                        v{req.purchase_order_version}
                      </span>
                      <StatusBadge status={req.status} />
                    </div>
                    <div className="mt-1 text-xs text-neutral-400">
                      Supplier: <strong className="text-neutral-200">{req.supplier_name}</strong>
                    </div>
                  </div>

                  <div className="text-right">
                    <div className="text-lg font-semibold text-[#4ade80]">
                      {Number(req.total_amount).toLocaleString()} {req.currency_code}
                    </div>
                    <motion.button
                      type="button"
                      whileTap={{ scale: 0.94 }}
                      transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                      onClick={() => copyHash(req)}
                      className="beelzebub-focus mt-1 inline-flex cursor-pointer items-center gap-1 font-mono text-[11px] text-neutral-500 transition-colors duration-150 hover:text-neutral-200"
                      title="Copy full SHA-256 hash"
                    >
                      <AnimatePresence mode="wait" initial={false}>
                        {copiedHashId === req.id ? (
                          <motion.span
                            key="copied"
                            initial={{ opacity: 0, scale: 0.85 }}
                            animate={{ opacity: 1, scale: 1 }}
                            exit={{ opacity: 0, scale: 0.85 }}
                            transition={{ duration: 0.14, ease: [0.16, 1, 0.3, 1] }}
                            className="inline-flex text-[#4ade80]"
                          >
                            <Check className="size-3" />
                          </motion.span>
                        ) : (
                          <motion.span
                            key="copy"
                            initial={{ opacity: 0, scale: 0.85 }}
                            animate={{ opacity: 1, scale: 1 }}
                            exit={{ opacity: 0, scale: 0.85 }}
                            transition={{ duration: 0.14, ease: [0.16, 1, 0.3, 1] }}
                            className="inline-flex"
                          >
                            <Copy className="size-3" />
                          </motion.span>
                        )}
                      </AnimatePresence>
                      <span>{req.content_hash.slice(0, 18)}…</span>
                    </motion.button>
                  </div>
                </div>

                <div className="amicro-stage mt-4 space-y-1.5 rounded-2xl p-3.5 text-xs">
                  {req.items.map((item) => (
                    <div
                      key={item.product_id}
                      className="flex items-center justify-between gap-2 text-neutral-300"
                    >
                      <span className="truncate">
                        <span className="font-mono text-neutral-400">{item.sku}</span> ·{' '}
                        {item.product_name}
                      </span>
                      <span className="shrink-0 font-mono">
                        {Number(item.quantity)} × {Number(item.unit_price).toFixed(2)} ={' '}
                        <strong className="text-white">
                          {Number(item.line_total).toLocaleString()}
                        </strong>
                      </span>
                    </div>
                  ))}
                </div>

                <div className="mt-4 space-y-3">
                  <div>
                    <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                      Reviewer Comment (Optional)
                    </label>
                    <input
                      type="text"
                      value={commentsById[req.id] ?? ''}
                      onChange={(e) =>
                        setCommentsById((prev) => ({ ...prev, [req.id]: e.target.value }))
                      }
                      placeholder="e.g. Approved within monthly budget"
                      className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-xs text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                    />
                  </div>

                  <div className="flex items-center gap-2.5">
                    <MotionButton
                      type="button"
                      variant="primary"
                      status={busyId === req.id ? 'loading' : 'idle'}
                      icon={<Check className="size-3.5" />}
                      onClick={() => handleDecide(req, 'APPROVED')}
                      className="flex-1 rounded-xl"
                    >
                      Approve PO v{req.purchase_order_version}
                    </MotionButton>

                    <MotionButton
                      type="button"
                      variant="danger"
                      status={busyId === req.id ? 'loading' : 'idle'}
                      icon={<X className="size-3.5" />}
                      onClick={() => handleDecide(req, 'REJECTED')}
                      className="flex-1 rounded-xl"
                    >
                      Reject
                    </MotionButton>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="amicro-card rounded-3xl p-6">
        <h3 className="mb-4 text-base font-semibold text-white">
          Purchase Orders ({purchaseOrders.length})
        </h3>

        {purchaseOrders.length === 0 ? (
          <p className="text-xs text-neutral-400">No purchase orders created yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-separate [border-spacing:0_6px] text-left text-sm">
              <thead>
                <tr className="text-xs uppercase tracking-wider text-neutral-500">
                  <th className="border-b border-white/[0.08] py-2.5 pl-4 pr-3">PO Number</th>
                  <th className="border-b border-white/[0.08] px-3 py-2.5">Supplier</th>
                  <th className="border-b border-white/[0.08] px-3 py-2.5 text-center">Version</th>
                  <th className="border-b border-white/[0.08] px-3 py-2.5 text-right">Total</th>
                  <th className="border-b border-white/[0.08] px-3 py-2.5">Status</th>
                  <th className="border-b border-white/[0.08] py-2.5 pl-3 pr-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {purchaseOrders.map((po) => {
                  const canEdit =
                    po.status === 'DRAFT' ||
                    po.status === 'PENDING_APPROVAL' ||
                    po.status === 'REQUIRES_REVIEW';
                  const canSubmit = po.status === 'DRAFT' || po.status === 'REQUIRES_REVIEW';
                  const rowCell =
                    'border-y border-white/[0.04] bg-[#0d0d0d]/50 transition-colors duration-150 group-hover:border-white/[0.10] group-hover:bg-white/[0.04]';
                  return (
                    <tr key={po.id} className="group">
                      <td
                        className={`rounded-l-2xl border-l py-3 pl-4 pr-3 font-mono text-xs font-semibold text-white ${rowCell}`}
                      >
                        {po.po_number}
                      </td>
                      <td className={`px-3 py-3 text-neutral-300 ${rowCell}`}>
                        {po.supplier_name}
                      </td>
                      <td className={`px-3 py-3 text-center text-xs text-neutral-400 ${rowCell}`}>
                        v{po.version}
                      </td>
                      <td className={`px-3 py-3 text-right font-mono text-white ${rowCell}`}>
                        {Number(po.total_amount).toLocaleString()} {po.currency_code}
                      </td>
                      <td className={`px-3 py-3 ${rowCell}`}>
                        <StatusBadge status={po.status} />
                      </td>
                      <td className={`rounded-r-2xl border-r py-3 pl-3 pr-4 text-right ${rowCell}`}>
                        <div className="inline-flex flex-wrap items-center justify-end gap-2">
                          {canEdit && po.items.length > 0 && (
                            <MotionButton
                              type="button"
                              variant="ghost"
                              size="xs"
                              icon={<Edit3 className="size-3" />}
                              onClick={() => openEditPo(po)}
                            >
                              Edit
                            </MotionButton>
                          )}
                          {canSubmit && (
                            <MotionButton
                              type="button"
                              variant="warning"
                              size="xs"
                              status={busyId === po.id ? 'loading' : 'idle'}
                              icon={<ArrowUpRight className="size-3" />}
                              onClick={() => handleResubmit(po)}
                            >
                              Submit v{po.version}
                            </MotionButton>
                          )}
                          {po.status === 'APPROVED' && (
                            <MotionButton
                              type="button"
                              variant="primary"
                              size="xs"
                              status={busyId === po.id ? 'loading' : 'idle'}
                              icon={<PackageCheck className="size-3.5" />}
                              onClick={() => handleExecute(po)}
                            >
                              Execute & Receive Stock
                            </MotionButton>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ModalShell
        open={editingPo !== null}
        onClose={() => setEditingPo(null)}
        title={
          editingPo
            ? `Edit ${editingPo.po_number} (v${editingPo.version} → v${editingPo.version + 1})`
            : ''
        }
        subtitle="Editing invalidates any pending approval so the updated version must be re-approved."
        maxWidthClass="max-w-lg"
      >
        {editingPo && (
          <form onSubmit={handleSaveEditPo} className="space-y-3 text-xs">
            <div className="amicro-stage space-y-2 rounded-2xl p-3">
              <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-neutral-400">
                <span>Product</span>
                <span>New Order Qty</span>
              </div>
              {editingPo.items.map((item) => (
                <div
                  key={item.product_id}
                  className="flex items-center justify-between gap-3"
                >
                  <div className="min-w-0 flex-1 truncate text-neutral-200">
                    {item.product_name}{' '}
                    <span className="font-mono text-neutral-400">({item.sku})</span>
                  </div>
                  <input
                    type="number"
                    step="0.001"
                    min="1"
                    required
                    value={editQuantities[item.product_id] ?? item.quantity}
                    onChange={(e) =>
                      setEditQuantities((prev) => ({
                        ...prev,
                        [item.product_id]: e.target.value,
                      }))
                    }
                    className="w-24 rounded-xl border border-white/[0.1] bg-[#121212] px-2.5 py-1.5 text-right font-mono text-white outline-none focus:border-[#4ade80]/60"
                  />
                </div>
              ))}
            </div>
            <div>
              <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                Revision Note (Optional)
              </label>
              <input
                type="text"
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
                placeholder="Reason for adjusting quantities..."
                className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
              />
            </div>
            <MotionButton
              type="submit"
              variant="primary"
              status={busyId === editingPo.id ? 'loading' : 'idle'}
              className="w-full rounded-xl"
            >
              {busyId === editingPo.id ? 'Saving...' : `Save PO v${editingPo.version + 1}`}
            </MotionButton>
          </form>
        )}
      </ModalShell>
    </div>
  );
}
