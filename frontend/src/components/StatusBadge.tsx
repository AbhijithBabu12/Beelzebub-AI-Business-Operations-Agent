interface StatusBadgeProps {
  status: string;
}

const STYLES: Record<string, string> = {
  APPROVED: 'bg-[#4ade80]/15 text-[#4ade80] border-[#4ade80]/30',
  RECORDED: 'bg-[#4ade80]/15 text-[#4ade80] border-[#4ade80]/30',
  COMPLETED: 'bg-[#4ade80]/15 text-[#4ade80] border-[#4ade80]/30',
  HEALTHY: 'bg-[#4ade80]/15 text-[#4ade80] border-[#4ade80]/30',
  AVAILABLE: 'bg-[#4ade80]/15 text-[#4ade80] border-[#4ade80]/30',

  PENDING: 'bg-[#facc15]/15 text-[#facc15] border-[#facc15]/30',
  PENDING_APPROVAL: 'bg-[#facc15]/15 text-[#facc15] border-[#facc15]/30',
  WAITING_FOR_APPROVAL: 'bg-[#facc15]/15 text-[#facc15] border-[#facc15]/30',
  LOW_STOCK: 'bg-[#facc15]/15 text-[#facc15] border-[#facc15]/30',
  LEAD_TIME_RISK: 'bg-amber-500/20 text-amber-300 border-amber-400/40',
  REQUIRES_REVIEW: 'bg-amber-500/20 text-amber-300 border-amber-400/40',
  PARTIALLY_PAID: 'bg-[#facc15]/15 text-[#facc15] border-[#facc15]/30',
  LIMITED: 'bg-[#facc15]/15 text-[#facc15] border-[#facc15]/30',

  OUT_OF_STOCK: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  REJECTED: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  FAILED: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  OVERDUE: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  INVALIDATED: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const cls =
    STYLES[status] ?? 'bg-white/[0.07] text-neutral-300 border-white/[0.12]';
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide uppercase ${cls}`}
    >
      {status.replace(/_/g, ' ')}
    </span>
  );
}
