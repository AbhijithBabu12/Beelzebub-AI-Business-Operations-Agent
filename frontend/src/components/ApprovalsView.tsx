import { useState } from 'react';
import { Check, Copy, FileCheck2, PackageCheck, ShieldAlert, X } from 'lucide-react';
import { motion } from 'motion/react';
import {
  api,
  type PendingApprovalDetail,
  type PurchaseOrderDetail,
} from '../lib/api';
import { triggerHaptic } from '../lib/haptics';
import SpotlightCard from './reactbits/SpotlightCard/SpotlightCard';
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
              <SpotlightCard
                key={req.id}
                theme="dark"
                spotlightColor="rgba(250, 204, 21, 0.12)"
                borderGlow={0.65}
                className="amicro-card rounded-3xl p-5"
              >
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
                    <button
                      type="button"
                      onClick={() => copyHash(req)}
                      className="mt-1 inline-flex cursor-pointer items-center gap-1 font-mono text-[11px] text-neutral-500 transition-colors duration-150 hover:text-neutral-200"
                      title="Copy full SHA-256 hash"
                    >
                      {copiedHashId === req.id ? (
                        <Check className="size-3 text-[#4ade80]" />
                      ) : (
                        <Copy className="size-3" />
                      )}
                      <span>{req.content_hash.slice(0, 18)}…</span>
                    </button>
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
                  <input
                    type="text"
                    value={commentsById[req.id] ?? ''}
                    onChange={(e) =>
                      setCommentsById((prev) => ({ ...prev, [req.id]: e.target.value }))
                    }
                    placeholder="Optional approval / rejection comment..."
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-xs text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                  />

                  <div className="flex items-center gap-2.5">
                    <motion.button
                      whileTap={{ scale: 0.96 }}
                      type="button"
                      disabled={busyId === req.id}
                      onClick={() => handleDecide(req, 'APPROVED')}
                      className="flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl bg-[#4ade80] py-2 text-xs font-semibold text-[#09120c] transition-colors duration-150 hover:bg-[#5ee890] disabled:opacity-60"
                    >
                      <Check className="size-3.5" />
                      <span>Approve PO v{req.purchase_order_version}</span>
                    </motion.button>

                    <motion.button
                      whileTap={{ scale: 0.96 }}
                      type="button"
                      disabled={busyId === req.id}
                      onClick={() => handleDecide(req, 'REJECTED')}
                      className="flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 py-2 text-xs font-semibold text-rose-300 transition-colors duration-150 hover:bg-rose-500/20 disabled:opacity-60"
                    >
                      <X className="size-3.5" />
                      <span>Reject</span>
                    </motion.button>
                  </div>
                </div>
              </SpotlightCard>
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
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-white/[0.08] text-xs uppercase tracking-wider text-neutral-500">
                  <th className="py-2.5 pr-3">PO Number</th>
                  <th className="px-3 py-2.5">Supplier</th>
                  <th className="px-3 py-2.5 text-center">Version</th>
                  <th className="px-3 py-2.5 text-right">Total</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="py-2.5 pl-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {purchaseOrders.map((po) => (
                  <tr key={po.id} className="hover:bg-white/[0.03]">
                    <td className="py-3 pr-3 font-mono text-xs font-semibold text-white">
                      {po.po_number}
                    </td>
                    <td className="px-3 py-3 text-neutral-300">{po.supplier_name}</td>
                    <td className="px-3 py-3 text-center text-xs text-neutral-400">
                      v{po.version}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-white">
                      {Number(po.total_amount).toLocaleString()} {po.currency_code}
                    </td>
                    <td className="px-3 py-3">
                      <StatusBadge status={po.status} />
                    </td>
                    <td className="py-3 pl-3 text-right">
                      {po.status === 'APPROVED' && (
                        <button
                          type="button"
                          disabled={busyId === po.id}
                          onClick={() => handleExecute(po)}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#4ade80]/15 px-3 py-1 text-xs font-semibold text-[#4ade80] transition-colors duration-150 hover:bg-[#4ade80]/25 disabled:opacity-60"
                        >
                          <PackageCheck className="size-3.5" />
                          <span>Execute & Receive Stock</span>
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
