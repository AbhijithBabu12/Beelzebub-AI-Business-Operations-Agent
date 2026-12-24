import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Boxes,
  Building2,
  Check,
  Edit3,
  Eye,
  EyeOff,
  FileCheck2,
  History,
  LogOut,
  Receipt,
  RefreshCw,
  Terminal,
  Truck,
  Users,
  Wallet,
} from 'lucide-react';
import { AnimatePresence, MotionConfig, motion } from 'motion/react';
import { AgentConsole, type AgentChatTurn } from './components/AgentConsole';
import { ApprovalsView } from './components/ApprovalsView';
import { FinanceAuditView } from './components/FinanceAuditView';
import { InventoryView } from './components/InventoryView';
import { LoginScreen } from './components/LoginScreen';
import { ModalShell } from './components/ModalShell';
import { MotionButton } from './components/MotionButton';
import Aurora from './components/reactbits/Aurora/Aurora';
import BlurText from './components/reactbits/BlurText/BlurText';
import CountUp from './components/reactbits/CountUp/CountUp';
import DotField from './components/reactbits/DotField/DotField';
import { Toast, type ToastMessage } from './components/Toast';
import {
  api,
  type AuditLogEntry,
  type BusinessMember,
  type Customer,
  type InventoryProduct,
  type InvoiceSummary,
  type Overview,
  type PendingApprovalDetail,
  type ProductCategory,
  type PurchaseOrderDetail,
  type SupplierSummary,
  type UserMe,
  type WorkflowSummary,
} from './lib/api';
import { triggerHaptic } from './lib/haptics';

type TabKey = 'command' | 'inventory' | 'approvals' | 'finance' | 'history';

const TABS: Array<{ key: TabKey; label: string; icon: typeof Terminal }> = [
  { key: 'command', label: 'Command', icon: Terminal },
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
  const [categories, setCategories] = useState<ProductCategory[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierSummary[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrderDetail[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<PendingApprovalDetail[]>([]);
  const [invoices, setInvoices] = useState<InvoiceSummary[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowSummary[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);

  // Multi-turn chat state + Ollama model selector
  const [agentThreadId, setAgentThreadId] = useState<string | null>(null);
  const [agentTurns, setAgentTurns] = useState<AgentChatTurn[]>([]);
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('');

  // Workspace / Team modal
  const [teamModalOpen, setTeamModalOpen] = useState(false);
  const [members, setMembers] = useState<BusinessMember[]>([]);
  const [newBizName, setNewBizName] = useState('');
  const [newBizCurrency, setNewBizCurrency] = useState('AED');
  const [newBizBudget, setNewBizBudget] = useState('');
  const [editingKpiBudget, setEditingKpiBudget] = useState(false);
  const [kpiBudgetDraft, setKpiBudgetDraft] = useState('');
  const [savingKpiBudget, setSavingKpiBudget] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteName, setInviteName] = useState('');
  const [inviteRole, setInviteRole] = useState('MANAGER');
  const [invitePassword, setInvitePassword] = useState('');
  const [showInvitePassword, setShowInvitePassword] = useState(false);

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
        const [ov, prods, cats, sups, pos, apps, invs, custs, wfs, logs, modInfo] =
          await Promise.all([
            api.overview(authToken, bizId),
            api.inventoryProducts(authToken, bizId),
            api.categories(authToken, bizId),
            api.suppliers(authToken, bizId),
            api.purchaseOrders(authToken, bizId),
            api.pendingApprovals(authToken, bizId),
            api.allInvoices(authToken, bizId),
            api.customers(authToken, bizId),
            api.workflows(authToken, bizId),
            api.auditLogs(authToken, bizId),
            api.agentModels(authToken, bizId),
          ]);
        setOverview(ov);
        setProducts(prods);
        setCategories(cats);
        setSuppliers(sups);
        setPurchaseOrders(pos);
        setPendingApprovals(apps);
        setInvoices(invs);
        setCustomers(custs);
        setWorkflows(wfs);
        setAuditLogs(logs);
        setAvailableModels(modInfo.models);
        setSelectedModel((prev) =>
          prev && modInfo.models.includes(prev) ? prev : modInfo.default_model,
        );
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
        const targetBiz =
          businessId && me.businesses.some((b) => b.id === businessId)
            ? businessId
            : (me.businesses[0]?.id ?? null);
        setBusinessId(targetBiz);
        if (targetBiz) {
          await loadWorkspaceData(token, targetBiz);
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
  }, [token, businessId, loadWorkspaceData]);

  const handleLogin = async (email: string, password: string) => {
    const res = await api.login(email, password);
    localStorage.setItem('beelzebub_token', res.access_token);
    setAgentTurns([]);
    setAgentThreadId(null);
    setToken(res.access_token);
  };

  const handleRegister = async (payload: {
    email: string;
    password: string;
    full_name: string;
    business_name: string;
    currency_code: string;
    purchasing_budget?: string | null;
  }) => {
    const res = await api.register(payload);
    localStorage.setItem('beelzebub_token', res.access_token);
    setAgentTurns([]);
    setAgentThreadId(null);
    setToken(res.access_token);
  };

  const handleLogout = () => {
    triggerHaptic('light');
    localStorage.removeItem('beelzebub_token');
    setToken(null);
    setUser(null);
    setBusinessId(null);
    setAgentTurns([]);
    setAgentThreadId(null);
  };

  const openTeamModal = async () => {
    if (!token || !businessId) return;
    triggerHaptic('light');
    setTeamModalOpen(true);
    try {
      setMembers(await api.listMembers(token, businessId));
    } catch {
      // ignore
    }
  };

  const handleCreateBusiness = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !newBizName.trim()) return;
    triggerHaptic('medium');
    try {
      const created = await api.createBusiness(token, {
        name: newBizName.trim(),
        currency_code: newBizCurrency,
        purchasing_budget: newBizBudget.trim() ? newBizBudget.trim() : null,
      });
      const me = await api.me(token);
      setUser(me);
      setBusinessId(created.id);
      setAgentTurns([]);
      setAgentThreadId(null);
      setNewBizName('');
      setNewBizBudget('');
      setTeamModalOpen(false);
      triggerHaptic('success');
      showToast('success', `Switched to new business: ${created.name}`);
    } catch (err) {
      triggerHaptic('error');
      showToast('error', err instanceof Error ? err.message : 'Failed to create business');
    }
  };

  const handleSaveBudget = async (nextBudget: string | null) => {
    if (!token || !businessId) return;
    triggerHaptic('medium');
    try {
      const updated = await api.updateBusinessBudget(token, businessId, nextBudget);
      setOverview((prev) =>
        prev ? { ...prev, purchasing_budget: updated.purchasing_budget } : prev,
      );
      setUser((prev) =>
        prev
          ? {
              ...prev,
              businesses: prev.businesses.map((b) =>
                b.id === businessId
                  ? { ...b, purchasing_budget: updated.purchasing_budget }
                  : b,
              ),
            }
          : prev,
      );
      triggerHaptic('success');
      showToast(
        'success',
        updated.purchasing_budget !== null
          ? `Saved purchasing budget: ${updated.currency_code} ${Number(updated.purchasing_budget).toLocaleString()}`
          : 'Cleared saved purchasing budget',
      );
    } catch (err) {
      triggerHaptic('error');
      showToast('error', err instanceof Error ? err.message : 'Failed to update budget');
      throw err;
    }
  };

  const handleInviteMember = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !businessId) return;
    triggerHaptic('medium');
    try {
      await api.inviteMember(token, businessId, {
        email: inviteEmail,
        full_name: inviteName,
        role: inviteRole,
        password: invitePassword || undefined,
      });
      setMembers(await api.listMembers(token, businessId));
      setInviteEmail('');
      setInviteName('');
      setInvitePassword('');
      triggerHaptic('success');
      showToast('success', 'Team member added to workspace');
    } catch (err) {
      triggerHaptic('error');
      showToast('error', err instanceof Error ? err.message : 'Invite failed');
    }
  };

  const activeBusiness =
    user?.businesses.find((b) => b.id === businessId) ?? user?.businesses[0];

  if (!token || !user || !businessId || !activeBusiness) {
    return (
      <MotionConfig reducedMotion="user">
        <LoginScreen onLogin={handleLogin} onRegister={handleRegister} />
        <Toast toast={toast} />
      </MotionConfig>
    );
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative min-h-screen bg-[#121212] text-[#f0f0f0]">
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

        <div className="pointer-events-none fixed inset-x-0 top-0 z-0 h-[440px] [mask-image:linear-gradient(to_bottom,black_35%,transparent_100%)]">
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
          <header className="amicro-card mb-6 flex flex-wrap items-center justify-between gap-x-4 gap-y-3 rounded-3xl px-4 py-3 sm:px-5 lg:flex-nowrap">
            <div className="order-1 flex min-w-0 items-center gap-3">
              <img
                src="/beelzebub-logo.png"
                alt="Beelzebub"
                className="h-10 w-auto shrink-0 object-contain drop-shadow-[0_4px_12px_rgba(74,222,128,0.18)]"
              />
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  {user.businesses.length > 1 ? (
                    <select
                      value={businessId}
                      onChange={(e) => {
                        triggerHaptic('light');
                        setBusinessId(e.target.value);
                        setAgentTurns([]);
                        setAgentThreadId(null);
                      }}
                      className="max-w-[180px] truncate rounded-xl border border-white/[0.1] bg-[#0d0d0d] px-2.5 py-1 text-sm font-semibold text-white outline-none focus:border-[#4ade80]/60 sm:max-w-[230px]"
                    >
                      {user.businesses.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} ({b.role})
                        </option>
                      ))}
                    </select>
                  ) : (
                    <BlurText
                      text={activeBusiness.name}
                      delay={25}
                      stepDuration={0.2}
                      animateBy="words"
                      className="truncate text-base font-semibold tracking-[-0.015em] text-white sm:text-lg"
                    />
                  )}
                  <span className="shrink-0 rounded-full border border-[#4ade80]/30 bg-[#4ade80]/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[#4ade80]">
                    {activeBusiness.role}
                  </span>
                </div>
                <p className="max-w-[240px] truncate text-xs text-neutral-400 sm:max-w-[300px]">
                  {activeBusiness.industry ?? 'Operations'} · {activeBusiness.currency_code} ·{' '}
                  {activeBusiness.timezone}
                </p>
              </div>
            </div>

            <nav className="order-3 flex w-full flex-wrap items-center justify-center gap-1 rounded-full border border-white/5 bg-[#181818] p-1 shadow-inner lg:order-2 lg:w-auto lg:flex-nowrap lg:justify-start">
              {TABS.map((tab) => {
                const Icon = tab.icon;
                const isActive = activeTab === tab.key;
                const badgeCount =
                  tab.key === 'approvals' ? pendingApprovals.length : 0;
                return (
                  <motion.button
                    key={tab.key}
                    type="button"
                    whileTap={{ scale: 0.96 }}
                    transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                    onClick={() => {
                      triggerHaptic('light');
                      setActiveTab(tab.key);
                    }}
                    className={`beelzebub-focus relative inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1.5 text-xs font-medium transition-colors duration-150 xl:px-3.5 ${
                      isActive ? 'text-white' : 'text-[#767676] hover:text-white'
                    }`}
                  >
                    {isActive && (
                      <motion.span
                        layoutId="header-nav-pill"
                        transition={{ type: 'spring', stiffness: 450, damping: 34 }}
                        className="absolute inset-0 rounded-full bg-[#2a2a2a] shadow-sm"
                      />
                    )}
                    <Icon className="relative z-10 size-3.5" />
                    <span className="relative z-10">{tab.label}</span>
                    {badgeCount > 0 && (
                      <span className="relative z-10 rounded-full bg-[#facc15] px-1.5 py-0.2 text-[10px] font-bold text-[#121212]">
                        {badgeCount}
                      </span>
                    )}
                  </motion.button>
                );
              })}
            </nav>

            <div className="order-2 ml-auto flex shrink-0 items-center gap-2 lg:order-3 lg:ml-0">
              <motion.button
                type="button"
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.94 }}
                transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                onClick={openTeamModal}
                title="Businesses & Team"
                className="beelzebub-focus flex size-9 cursor-pointer items-center justify-center rounded-full border border-white/[0.08] bg-white/[0.04] text-neutral-300 transition-[color,border-color,background-color] duration-150 hover:border-[#4ade80]/50 hover:bg-white/[0.08] hover:text-white"
              >
                <Users className="size-4" />
              </motion.button>

              <motion.button
                type="button"
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.94 }}
                transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                onClick={() => {
                  triggerHaptic('light');
                  void loadWorkspaceData(token, businessId);
                }}
                title="Refresh data"
                className="beelzebub-focus flex size-9 cursor-pointer items-center justify-center rounded-full border border-white/[0.08] bg-white/[0.04] text-neutral-300 transition-[color,border-color,background-color] duration-150 hover:border-white/[0.22] hover:bg-white/[0.08] hover:text-white"
              >
                <RefreshCw className={`size-4 ${loading ? 'animate-spin' : ''}`} />
              </motion.button>

              <div className="hidden max-w-[165px] text-right sm:block">
                <div className="truncate text-xs font-medium text-white">{user.full_name}</div>
                <div className="truncate text-[11px] text-neutral-500">{user.email}</div>
              </div>

              <motion.button
                type="button"
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.94 }}
                transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                onClick={handleLogout}
                title="Sign out"
                className="beelzebub-focus flex size-9 cursor-pointer items-center justify-center rounded-full border border-white/[0.08] bg-white/[0.04] text-neutral-400 transition-[color,border-color,background-color] duration-150 hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300"
              >
                <LogOut className="size-4" />
              </motion.button>
            </div>
          </header>

          {overview && (
            <section className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              <div className="amicro-card rounded-3xl p-5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium uppercase tracking-wider text-neutral-400">
                    Low / At-Risk SKUs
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
              </div>

              <div className="amicro-card rounded-3xl p-5">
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
              </div>

              <div className="amicro-card rounded-3xl p-5">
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
              </div>

              <div className="amicro-card rounded-3xl p-5">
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
              </div>

              <div className="amicro-card rounded-3xl p-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium uppercase tracking-wider text-neutral-400">
                    Purchasing Budget
                  </span>
                  <div className="flex items-center gap-1.5">
                    {(activeBusiness.role === 'OWNER' ||
                      activeBusiness.role === 'ADMIN' ||
                      activeBusiness.role === 'MANAGER') &&
                      !editingKpiBudget && (
                        <button
                          type="button"
                          onClick={() => {
                            triggerHaptic('light');
                            setKpiBudgetDraft(
                              overview.purchasing_budget !== null
                                ? String(Number(overview.purchasing_budget))
                                : '',
                            );
                            setEditingKpiBudget(true);
                          }}
                          title="Edit available purchasing budget"
                          className="cursor-pointer rounded-full border border-white/[0.08] bg-white/[0.04] px-2 py-0.5 text-[10px] font-medium text-neutral-300 transition-colors hover:border-[#4ade80]/40 hover:text-white"
                        >
                          <span className="inline-flex items-center gap-1">
                            <Edit3 className="size-2.5" />
                            Edit
                          </span>
                        </button>
                      )}
                    <Wallet className="size-4 text-[#4ade80]" />
                  </div>
                </div>
                {editingKpiBudget ? (
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      setSavingKpiBudget(true);
                      try {
                        await handleSaveBudget(
                          kpiBudgetDraft.trim() ? kpiBudgetDraft.trim() : null,
                        );
                        setEditingKpiBudget(false);
                      } finally {
                        setSavingKpiBudget(false);
                      }
                    }}
                    className="mt-2.5 flex items-center gap-1.5"
                  >
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={kpiBudgetDraft}
                      onChange={(e) => setKpiBudgetDraft(e.target.value)}
                      placeholder={`Amount (${overview.currency_code})`}
                      className="w-full min-w-0 rounded-xl border border-white/[0.1] bg-[#0d0d0d] px-2.5 py-1.5 text-sm text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                    />
                    <button
                      type="submit"
                      disabled={savingKpiBudget}
                      aria-label="Save budget"
                      className="cursor-pointer rounded-xl bg-[#4ade80] p-1.5 text-[#09120c] hover:bg-[#5ee890]"
                    >
                      <Check className="size-4" />
                    </button>
                  </form>
                ) : (
                  <div className="mt-2 flex items-baseline gap-2">
                    {overview.purchasing_budget !== null ? (
                      <CountUp
                        to={Number(overview.purchasing_budget)}
                        duration={0.28}
                        separator=","
                        suffix={` ${overview.currency_code}`}
                        className="text-3xl font-semibold tracking-tight text-white"
                      />
                    ) : (
                      <span className="text-xl font-semibold text-neutral-400">Not set</span>
                    )}
                  </div>
                )}
              </div>
            </section>
          )}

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
                  turns={agentTurns}
                  threadId={agentThreadId}
                  currencyCode={activeBusiness.currency_code}
                  purchasingBudget={
                    overview?.purchasing_budget ?? activeBusiness.purchasing_budget ?? null
                  }
                  purchaseOrders={purchaseOrders}
                  pendingApprovals={pendingApprovals}
                  canEditBudget={
                    activeBusiness.role === 'OWNER' ||
                    activeBusiness.role === 'ADMIN' ||
                    activeBusiness.role === 'MANAGER'
                  }
                  onSaveBudget={handleSaveBudget}
                  availableModels={availableModels}
                  selectedModel={selectedModel}
                  onSelectModel={setSelectedModel}
                  onNewThread={() => {
                    setAgentTurns([]);
                    setAgentThreadId(null);
                  }}
                  onStreamAgent={async (payload, handlers) => {
                    try {
                      const res = await api.streamAgent(token, businessId, payload, {
                        onStatus: handlers.onStatus,
                        onToken: handlers.onToken,
                        onResult: (finalRes) => {
                          setAgentThreadId(finalRes.thread_id);
                          setAgentTurns((prev) => [
                            ...prev,
                            { id: finalRes.workflow_id, prompt: payload.message, response: finalRes },
                          ]);
                          handlers.onResult(finalRes);
                        },
                      });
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
                  purchasingBudget={
                    overview?.purchasing_budget ?? activeBusiness.purchasing_budget ?? null
                  }
                  defaultLocationId={overview?.default_location_id ?? null}
                  products={products}
                  categories={categories}
                  suppliers={suppliers}
                  onRefresh={() => loadWorkspaceData(token, businessId)}
                  onOpenApprovals={() => setActiveTab('approvals')}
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
                  invoices={invoices}
                  customers={customers}
                  workflows={workflows}
                  auditLogs={auditLogs}
                  onRefresh={() => loadWorkspaceData(token, businessId)}
                  onToast={showToast}
                />
              )}
            </motion.main>
          </AnimatePresence>
        </div>

        <ModalShell
          open={teamModalOpen}
          onClose={() => setTeamModalOpen(false)}
          title={`Workspaces & Team (${activeBusiness.name})`}
          icon={<Building2 className="size-4 text-[#4ade80]" />}
          maxWidthClass="max-w-lg"
        >
          <div className="space-y-5">
            <div className="amicro-stage space-y-2 rounded-2xl p-3.5 text-xs">
              <div className="font-semibold text-neutral-300">
                Team Members ({members.length})
              </div>
              {members.map((m) => (
                <div key={m.user_id} className="flex items-center justify-between">
                  <span className="text-neutral-200">
                    {m.full_name} <span className="text-neutral-500">({m.email})</span>
                  </span>
                  <span className="rounded-full bg-white/[0.08] px-2 py-0.5 text-[10px] font-semibold text-[#4ade80]">
                    {m.role}
                  </span>
                </div>
              ))}
            </div>

            {(activeBusiness.role === 'OWNER' || activeBusiness.role === 'ADMIN') && (
              <form onSubmit={handleInviteMember} className="space-y-2.5 text-xs">
                <div className="font-semibold text-neutral-300">Invite / Add Member</div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                      Full Name
                    </label>
                    <input
                      type="text"
                      required
                      value={inviteName}
                      onChange={(e) => setInviteName(e.target.value)}
                      placeholder="e.g. Nadia Hassan"
                      className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                      Email
                    </label>
                    <input
                      type="email"
                      required
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="name@company.com"
                      className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                      Role
                    </label>
                    <select
                      value={inviteRole}
                      onChange={(e) => setInviteRole(e.target.value)}
                      className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                    >
                      <option value="ADMIN">ADMIN (Full access)</option>
                      <option value="MANAGER">MANAGER (Can approve POs)</option>
                      <option value="STAFF">STAFF (Stock & drafts only)</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                      Initial Password (New User)
                    </label>
                    <div className="relative">
                      <input
                        type={showInvitePassword ? 'text' : 'password'}
                        value={invitePassword}
                        onChange={(e) => setInvitePassword(e.target.value)}
                        placeholder="Min 6 chars"
                        className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] py-2 pr-9 pl-3 text-white outline-none focus:border-[#4ade80]/60"
                      />
                      <button
                        type="button"
                        onClick={() => setShowInvitePassword((v) => !v)}
                        aria-label={showInvitePassword ? 'Hide password' : 'Show password'}
                        className="absolute top-1/2 right-2 -translate-y-1/2 cursor-pointer p-1 text-neutral-400 hover:text-white"
                      >
                        {showInvitePassword ? (
                          <EyeOff className="size-3.5" />
                        ) : (
                          <Eye className="size-3.5" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>
                <MotionButton type="submit" variant="secondary" className="w-full">
                  Add Team Member
                </MotionButton>
              </form>
            )}

            <form
              onSubmit={handleCreateBusiness}
              className="space-y-2.5 border-t border-white/[0.08] pt-4 text-xs"
            >
              <div className="font-semibold text-neutral-300">Create New Business</div>
              <div className="flex gap-2">
                <div className="flex-1">
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Business Name
                  </label>
                  <input
                    type="text"
                    required
                    value={newBizName}
                    onChange={(e) => setNewBizName(e.target.value)}
                    placeholder="e.g. Horizon Electronics LLC"
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  />
                </div>
                <div className="w-24">
                  <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                    Currency
                  </label>
                  <select
                    value={newBizCurrency}
                    onChange={(e) => setNewBizCurrency(e.target.value)}
                    className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                  >
                    <option value="AED">AED</option>
                    <option value="USD">USD</option>
                    <option value="EUR">EUR</option>
                    <option value="INR">INR</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="mb-1 block text-[11px] uppercase tracking-wider text-neutral-400">
                  Available Purchasing Budget ({newBizCurrency}, Optional)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={newBizBudget}
                  onChange={(e) => setNewBizBudget(e.target.value)}
                  placeholder="e.g. 50000"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2 text-white outline-none focus:border-[#4ade80]/60"
                />
              </div>
              <MotionButton type="submit" variant="primary" className="w-full">
                Create & Switch Business
              </MotionButton>
            </form>
          </div>
        </ModalShell>

        <Toast toast={toast} />
      </div>
    </MotionConfig>
  );
}

export default App;
