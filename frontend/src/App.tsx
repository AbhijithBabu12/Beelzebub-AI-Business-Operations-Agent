import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Boxes,
  FileCheck2,
  History,
  LogOut,
  Receipt,
  RefreshCw,
  Truck,
} from 'lucide-react';
import { AnimatePresence, MotionConfig, motion } from 'motion/react';
import { AgentConsole } from './components/AgentConsole';
import { ApprovalsView } from './components/ApprovalsView';
import { FinanceAuditView } from './components/FinanceAuditView';
import { InventoryView } from './components/InventoryView';
import { LoginScreen } from './components/LoginScreen';
import Aurora from './components/reactbits/Aurora/Aurora';
import BlurText from './components/reactbits/BlurText/BlurText';
import CountUp from './components/reactbits/CountUp/CountUp';
import DotField from './components/reactbits/DotField/DotField';
import SpotlightCard from './components/reactbits/SpotlightCard/SpotlightCard';
import { Toast, type ToastMessage } from './components/Toast';
import {
  api,
  type AgentRunResponse,
  type AuditLogEntry,
  type InventoryProduct,
  type InvoiceSummary,
  type Overview,
  type PendingApprovalDetail,
  type PurchaseOrderDetail,
  type SupplierSummary,
  type UserMe,
  type WorkflowSummary,
} from './lib/api';
import { triggerHaptic } from './lib/haptics';

type TabKey = 'command' | 'inventory' | 'approvals' | 'finance' | 'history';

const TABS: Array<{ key: TabKey; label: string; icon: typeof Bot }> = [
  { key: 'command', label: 'AI Command', icon: Bot },
  { key: 'inventory', label: 'Inventory & Suppliers', icon: Boxes },
  { key: 'approvals', label: 'Approvals & POs', icon: FileCheck2 },
  { key: 'finance', label: 'Invoices', icon: Receipt },
  { key: 'history', label: 'Audit History', icon: History },
];

export function App() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem('beelzebub_token'),
  );
  const [user, setUser] = useState<UserMe | null>(null);
  const [businessId, setBusinessId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>('command');
  const [loading, setLoading] = useState(false);

  const [overview, setOverview] = useState<Overview | null>(null);
  const [products, setProducts] = useState<InventoryProduct[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierSummary[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrderDetail[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<PendingApprovalDetail[]>([]);
  const [overdueInvoices, setOverdueInvoices] = useState<InvoiceSummary[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowSummary[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [agentResult, setAgentResult] = useState<AgentRunResponse | null>(null);

  const [toast, setToast] = useState<ToastMessage | null>(null);

  const showToast = useCallback((kind: 'success' | 'error', text: string) => {
    setToast({ id: Date.now(), kind, text });
    setTimeout(() => {
      setToast((curr) => (curr && Date.now() - curr.id >= 2900 ? null : curr));
    }, 3000);
  }, []);

  const loadWorkspaceData = useCallback(
    async (authToken: string, bizId: string) => {
      setLoading(true);
      try {
        const [ov, prods, sups, pos, apps, invs, wfs, logs] = await Promise.all([
          api.overview(authToken, bizId),
          api.inventoryProducts(authToken, bizId),
          api.suppliers(authToken, bizId),
          api.purchaseOrders(authToken, bizId),
          api.pendingApprovals(authToken, bizId),
          api.overdueInvoices(authToken, bizId),
          api.workflows(authToken, bizId),
          api.auditLogs(authToken, bizId),
        ]);
        setOverview(ov);
        setProducts(prods);
        setSuppliers(sups);
        setPurchaseOrders(pos);
        setPendingApprovals(apps);
        setOverdueInvoices(invs);
        setWorkflows(wfs);
        setAuditLogs(logs);
      } catch (err) {
        showToast('error', err instanceof Error ? err.message : 'Failed to load workspace');
      } finally {
        setLoading(false);
      }
    },
    [showToast],
  );

  useEffect(() => {
    if (!token) return;
    let active = true;
    (async () => {
      try {
        const me = await api.me(token);
        if (!active) return;
        setUser(me);
        const firstBiz = me.businesses[0]?.id ?? null;
        setBusinessId(firstBiz);
        if (firstBiz) {
          await loadWorkspaceData(token, firstBiz);
        }
      } catch {
        if (!active) return;
        localStorage.removeItem('beelzebub_token');
        setToken(null);
        setUser(null);
      }
    })();
    return () => {
      active = false;
    };
  }, [token, loadWorkspaceData]);

  const handleLogin = async (email: string, password: string) => {
    const res = await api.login(email, password);
    localStorage.setItem('beelzebub_token', res.access_token);
    setToken(res.access_token);
  };

  const handleLogout = () => {
    triggerHaptic('light');
    localStorage.removeItem('beelzebub_token');
    setToken(null);
    setUser(null);
    setBusinessId(null);
  };

  const activeBusiness = user?.businesses.find((b) => b.id === businessId) ?? user?.businesses[0];

  if (!token || !user || !businessId || !activeBusiness) {
    return (
      <MotionConfig reducedMotion="user">
        <LoginScreen onLogin={handleLogin} />
        <Toast toast={toast} />
      </MotionConfig>
    );
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative min-h-screen bg-[#121212] text-[#f0f0f0]">
        {/* React Bits interactive operational grid background */}
        <div className="pointer-events-none fixed inset-0 z-0">
          <DotField
            dotRadius={1.35}
            dotSpacing={28}
            pattern="grid"
            gradientFrom="#4ade80"
            gradientTo="#059669"
            glowColor="#4ade80"
            glowIntensity={0.75}
            baseOpacity={0.11}
            opacity={0.65}
            interactive
          />
        </div>

        {/* Subtle top Aurora glow matching Chibi Beelzebub mint & gold */}
        <div className="pointer-events-none fixed inset-x-0 top-0 z-0 h-[240px]">
          <Aurora
            colorStops={['#064e3b', '#34d399', '#facc15']}
            amplitude={0.8}
            blend={0.6}
            speed={0.45}
            opacity={0.18}
            mouseInteraction={false}
          />
        </div>

        <div className="relative z-10 mx-auto max-w-[1600px] px-4 pt-5 pb-16 sm:px-8 lg:px-12">
          {/* Header */}
          <header className="amicro-card mb-6 flex flex-wrap items-center justify-between gap-4 rounded-3xl px-5 py-3.5">
            <div className="flex items-center gap-4">
              <div className="amicro-stage flex items-center rounded-2xl px-3 py-1.5">
                <img
                  src="/beelzebub-logo.png"
                  alt="Beelzebub"
                  className="h-10 w-auto object-contain"
                />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <BlurText
                    text={activeBusiness.name}
                    delay={25}
                    stepDuration={0.2}
                    animateBy="words"
                    className="text-base font-semibold tracking-[-0.015em] text-white sm:text-lg"
                  />
                  <span className="rounded-full border border-[#4ade80]/30 bg-[#4ade80]/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[#4ade80]">
                    {activeBusiness.role}
                  </span>
                </div>
                <p className="text-xs text-neutral-400">
                  {activeBusiness.industry ?? 'Operations'} · {activeBusiness.currency_code} ·{' '}
                  {activeBusiness.timezone}
                </p>
              </div>
            </div>

            {/* Amicro Pill Navigation Bar */}
            <nav className="flex flex-wrap items-center gap-1 rounded-full border border-white/5 bg-[#181818] p-1 shadow-inner">
              {TABS.map((tab) => {
                const Icon = tab.icon;
                const isActive = activeTab === tab.key;
                const badgeCount =
                  tab.key === 'approvals' ? pendingApprovals.length : 0;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => {
                      triggerHaptic('light');
                      setActiveTab(tab.key);
                    }}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors duration-150 ${
                      isActive
                        ? 'bg-[#2a2a2a] text-white shadow-sm'
                        : 'text-[#767676] hover:text-white'
                    }`}
                  >
                    <Icon className="size-3.5" />
                    <span>{tab.label}</span>
                    {badgeCount > 0 && (
                      <span className="rounded-full bg-[#facc15] px-1.5 py-0.2 text-[10px] font-bold text-[#121212]">
                        {badgeCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => {
                  triggerHaptic('light');
                  void loadWorkspaceData(token, businessId);
                }}
                title="Refresh data"
                className="flex size-9 cursor-pointer items-center justify-center rounded-full border border-white/[0.08] bg-white/[0.04] text-neutral-300 transition-colors duration-150 hover:border-white/[0.2] hover:text-white"
              >
                <RefreshCw className={`size-4 ${loading ? 'animate-spin' : ''}`} />
              </button>

              <div className="hidden text-right sm:block">
                <div className="text-xs font-medium text-white">{user.full_name}</div>
                <div className="text-[11px] text-neutral-500">{user.email}</div>
              </div>

              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                className="flex size-9 cursor-pointer items-center justify-center rounded-full border border-white/[0.08] bg-white/[0.04] text-neutral-400 transition-colors duration-150 hover:border-rose-500/40 hover:text-rose-300"
              >
                <LogOut className="size-4" />
              </button>
            </div>
          </header>

          {/* KPI Strip */}
          {overview && (
            <section className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <SpotlightCard
                theme="dark"
                spotlightColor="rgba(250, 204, 21, 0.14)"
                className="amicro-card rounded-3xl p-5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium uppercase tracking-wider text-neutral-400">
                    Low / Out of Stock
                  </span>
                  <AlertTriangle className="size-4 text-[#facc15]" />
                </div>
                <div className="mt-2 flex items-baseline gap-2">
                  <CountUp
                    to={overview.low_stock_count}
                    duration={0.28}
                    className="text-3xl font-semibold tracking-tight text-white"
                  />
                  <span className="text-xs text-neutral-400">
                    of {overview.total_products} SKUs ({overview.out_of_stock_count} zero stock)
                  </span>
                </div>
              </SpotlightCard>

              <SpotlightCard
                theme="dark"
                spotlightColor="rgba(74, 222, 128, 0.14)"
                className="amicro-card rounded-3xl p-5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium uppercase tracking-wider text-neutral-400">
                    Active Suppliers
                  </span>
                  <Truck className="size-4 text-[#4ade80]" />
                </div>
                <div className="mt-2 flex items-baseline gap-2">
                  <CountUp
                    to={overview.active_suppliers_count}
                    duration={0.28}
                    className="text-3xl font-semibold tracking-tight text-white"
                  />
                  <span className="text-xs text-neutral-400">verified partners</span>
                </div>
              </SpotlightCard>

              <SpotlightCard
                theme="dark"
                spotlightColor="rgba(250, 204, 21, 0.16)"
                className="amicro-card rounded-3xl p-5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium uppercase tracking-wider text-neutral-400">
                    Pending Approvals
                  </span>
                  <FileCheck2 className="size-4 text-[#facc15]" />
                </div>
                <div className="mt-2 flex items-baseline gap-2">
                  <CountUp
                    to={overview.pending_approvals_count}
                    duration={0.28}
                    className="text-3xl font-semibold tracking-tight text-white"
                  />
                  <span className="text-xs text-neutral-400">awaiting human sign-off</span>
                </div>
              </SpotlightCard>

              <SpotlightCard
                theme="dark"
                spotlightColor="rgba(251, 113, 133, 0.14)"
                className="amicro-card rounded-3xl p-5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium uppercase tracking-wider text-neutral-400">
                    Overdue Receivables
                  </span>
                  <Receipt className="size-4 text-rose-400" />
                </div>
                <div className="mt-2 flex items-baseline gap-2">
                  <CountUp
                    to={Number(overview.overdue_balance_total)}
                    duration={0.28}
                    separator=","
                    suffix={` ${overview.currency_code}`}
                    className="text-3xl font-semibold tracking-tight text-white"
                  />
                  <span className="text-xs text-neutral-400">
                    ({overview.overdue_invoices_count} inv)
                  </span>
                </div>
              </SpotlightCard>
            </section>
          )}

          {/* Active Tab Content */}
          <AnimatePresence mode="wait">
            <motion.main
              key={activeTab}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            >
              {activeTab === 'command' && (
                <AgentConsole
                  result={agentResult}
                  onResult={setAgentResult}
                  onRunAgent={async (payload) => {
                    try {
                      const res = await api.runAgent(token, businessId, payload);
                      await loadWorkspaceData(token, businessId);
                      showToast(
                        'success',
                        res.approval_requests.length > 0
                          ? `Prepared ${res.approval_requests.length} draft PO(s) for approval`
                          : 'Agent workflow completed',
                      );
                      return res;
                    } catch (err) {
                      showToast(
                        'error',
                        err instanceof Error ? err.message : 'Agent run failed',
                      );
                      throw err;
                    }
                  }}
                  onOpenApprovals={() => setActiveTab('approvals')}
                />
              )}

              {activeTab === 'inventory' && (
                <InventoryView
                  token={token}
                  businessId={businessId}
                  currencyCode={activeBusiness.currency_code}
                  defaultLocationId={overview?.default_location_id ?? null}
                  products={products}
                  suppliers={suppliers}
                  onRefresh={() => loadWorkspaceData(token, businessId)}
                  onToast={showToast}
                />
              )}

              {activeTab === 'approvals' && (
                <ApprovalsView
                  token={token}
                  businessId={businessId}
                  userRole={activeBusiness.role}
                  defaultLocationId={overview?.default_location_id ?? null}
                  pendingApprovals={pendingApprovals}
                  purchaseOrders={purchaseOrders}
                  onRefresh={() => loadWorkspaceData(token, businessId)}
                  onToast={showToast}
                />
              )}

              {(activeTab === 'finance' || activeTab === 'history') && (
                <FinanceAuditView
                  mode={activeTab}
                  token={token}
                  businessId={businessId}
                  overdueInvoices={overdueInvoices}
                  workflows={workflows}
                  auditLogs={auditLogs}
                  onRefresh={() => loadWorkspaceData(token, businessId)}
                  onToast={showToast}
                />
              )}
            </motion.main>
          </AnimatePresence>
        </div>

        <Toast toast={toast} />
      </div>
    </MotionConfig>
  );
}

export default App;
