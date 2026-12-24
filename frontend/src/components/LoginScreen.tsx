import { useState, type FormEvent } from 'react';
import { ArrowRight, Building2, Eye, EyeOff, Lock, Mail, ShieldCheck, User } from 'lucide-react';
import { AnimatePresence, motion } from 'motion/react';
import { triggerHaptic } from '../lib/haptics';
import { MotionButton } from './MotionButton';
import Aurora from './reactbits/Aurora/Aurora';
import BlurText from './reactbits/BlurText/BlurText';
import DotField from './reactbits/DotField/DotField';

interface LoginScreenProps {
  onLogin: (email: string, password: string) => Promise<void>;
  onRegister: (payload: {
    email: string;
    password: string;
    full_name: string;
    business_name: string;
    currency_code: string;
    purchasing_budget?: string | null;
  }) => Promise<void>;
}

const DEMO_ACCOUNTS = [
  { label: 'Owner', email: 'owner@gulfspark.ae', hint: 'Full approval & execution' },
  { label: 'Manager', email: 'manager@gulfspark.ae', hint: 'Can approve POs' },
  { label: 'Staff', email: 'staff@gulfspark.ae', hint: 'Drafts only (blocked)' },
];

export function LoginScreen({ onLogin, onRegister }: LoginScreenProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('owner@gulfspark.ae');
  const [password, setPassword] = useState('DemoPass123!');
  const [showPassword, setShowPassword] = useState(false);
  const [fullName, setFullName] = useState('');
  const [businessName, setBusinessName] = useState('');
  const [currencyCode, setCurrencyCode] = useState('AED');
  const [purchasingBudget, setPurchasingBudget] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    triggerHaptic('medium');
    try {
      if (mode === 'login') {
        await onLogin(email, password);
      } else {
        await onRegister({
          email,
          password,
          full_name: fullName,
          business_name: businessName,
          currency_code: currencyCode,
          purchasing_budget: purchasingBudget.trim() ? purchasingBudget.trim() : null,
        });
      }
      triggerHaptic('success');
    } catch (err) {
      triggerHaptic('error');
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[#121212] px-4 py-10">
      <div className="pointer-events-none fixed inset-0 z-0">
        <DotField
          dotRadius={1.35}
          dotSpacing={26}
          pattern="grid"
          gradientFrom="#4ade80"
          gradientTo="#059669"
          glowColor="#4ade80"
          glowIntensity={0}
          baseOpacity={0.12}
          opacity={0.6}
          interactive={false}
        />
      </div>

      <div className="pointer-events-none fixed inset-x-0 top-0 z-0 h-[520px] [mask-image:linear-gradient(to_bottom,black_35%,transparent_100%)]">
        <Aurora
          colorStops={['#064e3b', '#34d399', '#facc15']}
          amplitude={0.9}
          blend={0.55}
          speed={0.5}
          opacity={0.32}
          mouseInteraction={false}
        />
      </div>

      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
        className="relative z-10 w-full max-w-md"
      >
        <div className="amicro-card rounded-3xl p-7 sm:p-8">
          <div className="flex flex-col items-center text-center">
            <img
              src="/beelzebub-logo.png"
              alt="Beelzebub Logo"
              className="mb-4 h-24 w-auto object-contain drop-shadow-[0_12px_28px_rgba(74,222,128,0.22)]"
            />

            <BlurText
              text="Private AI Operations Command Center"
              delay={30}
              stepDuration={0.22}
              animateBy="words"
              direction="bottom"
              className="justify-center text-xl font-semibold tracking-[-0.019em] text-white sm:text-2xl"
            />
            <p className="mt-1 text-xs text-neutral-400">
              Local-first business intelligence, deterministic purchasing & human-approved execution.
            </p>
          </div>

          <div className="mt-5 grid grid-cols-2 rounded-full border border-white/5 bg-[#181818] p-1">
            {(['login', 'register'] as const).map((tab) => {
              const isActive = mode === tab;
              return (
                <motion.button
                  key={tab}
                  type="button"
                  whileTap={{ scale: 0.96 }}
                  transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                  onClick={() => {
                    triggerHaptic('light');
                    setMode(tab);
                    setError(null);
                    if (tab === 'register') {
                      setEmail('');
                      setPassword('');
                    } else {
                      setEmail('owner@gulfspark.ae');
                      setPassword('DemoPass123!');
                    }
                  }}
                  className={`beelzebub-focus relative cursor-pointer rounded-full py-1.5 text-xs font-medium transition-colors duration-150 ${
                    isActive ? 'text-white' : 'text-[#767676] hover:text-white'
                  }`}
                >
                  {isActive && (
                    <motion.span
                      layoutId="auth-mode-pill"
                      transition={{ type: 'spring', stiffness: 450, damping: 34 }}
                      className="absolute inset-0 rounded-full bg-[#2a2a2a] shadow-sm"
                    />
                  )}
                  <span className="relative z-10">
                    {tab === 'login' ? 'Sign In' : 'Create Business'}
                  </span>
                </motion.button>
              );
            })}
          </div>

          <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
            <AnimatePresence initial={false}>
              {mode === 'register' && (
                <motion.div
                  key="register-fields"
                  initial={{ opacity: 0, y: -6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
                  className="space-y-3.5"
                >
                  <div>
                    <label className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-neutral-400">
                      Your Full Name
                    </label>
                    <div className="relative">
                      <User className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-neutral-500" />
                      <input
                        type="text"
                        required
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="e.g. Tariq Al Mansoori"
                        className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] py-2.5 pr-4 pl-10 text-sm text-white placeholder-neutral-500 outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
                      />
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <div className="flex-1">
                      <label className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-neutral-400">
                        Business Name
                      </label>
                      <div className="relative">
                        <Building2 className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-neutral-500" />
                        <input
                          type="text"
                          required
                          value={businessName}
                          onChange={(e) => setBusinessName(e.target.value)}
                          placeholder="e.g. Nova Tech Trading"
                          className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] py-2.5 pr-4 pl-10 text-sm text-white placeholder-neutral-500 outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
                        />
                      </div>
                    </div>
                    <div className="w-24">
                      <label className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-neutral-400">
                        Currency
                      </label>
                      <select
                        value={currencyCode}
                        onChange={(e) => setCurrencyCode(e.target.value)}
                        className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2.5 text-sm text-white outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
                      >
                        <option value="AED">AED</option>
                        <option value="USD">USD</option>
                        <option value="EUR">EUR</option>
                        <option value="INR">INR</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-neutral-400">
                      Available Purchasing Budget ({currencyCode}, Optional)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={purchasingBudget}
                      onChange={(e) => setPurchasingBudget(e.target.value)}
                      placeholder="e.g. 50000 (cash available for reorders)"
                      className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] px-3 py-2.5 text-sm text-white placeholder-neutral-500 outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
                    />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            <div>
              <label className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-neutral-400">
                Email Address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-neutral-500" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@company.com"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] py-2.5 pr-4 pl-10 text-sm text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-neutral-400">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-neutral-500" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 6 characters"
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] py-2.5 pr-11 pl-10 text-sm text-white placeholder-neutral-500 outline-none focus:border-[#4ade80]/60"
                />
                <button
                  type="button"
                  onClick={() => {
                    triggerHaptic('light');
                    setShowPassword((prev) => !prev);
                  }}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  title={showPassword ? 'Hide password' : 'Show password'}
                  className="beelzebub-focus absolute top-1/2 right-2.5 -translate-y-1/2 cursor-pointer rounded-lg p-1.5 text-neutral-400 transition-colors duration-150 hover:bg-white/[0.08] hover:text-white"
                >
                  {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}

            <MotionButton
              type="submit"
              variant="primary"
              size="md"
              status={submitting ? 'loading' : 'idle'}
              icon={<ArrowRight className="size-4" />}
              className="w-full rounded-xl"
            >
              {submitting
                ? 'Please wait...'
                : mode === 'login'
                  ? 'Enter Workspace'
                  : 'Create Account & Workspace'}
            </MotionButton>
          </form>

          {mode === 'login' && (
            <div className="mt-5 border-t border-white/[0.07] pt-4">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-neutral-400">
                <ShieldCheck className="size-3.5 text-[#facc15]" />
                <span>Quick-fill Gulf Spark Electronics demo accounts</span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {DEMO_ACCOUNTS.map((acct) => (
                  <motion.button
                    key={acct.label}
                    type="button"
                    whileHover={{ y: -1 }}
                    whileTap={{ scale: 0.96 }}
                    transition={{ type: 'spring', stiffness: 460, damping: 32 }}
                    title={acct.hint}
                    onClick={() => {
                      triggerHaptic('light');
                      setEmail(acct.email);
                      setPassword('DemoPass123!');
                    }}
                    className={`beelzebub-focus cursor-pointer rounded-xl border px-2.5 py-2 text-left transition-[color,border-color,background-color] duration-150 ${
                      email === acct.email
                        ? 'border-[#4ade80]/40 bg-[#2a2a2a] text-white'
                        : 'border-white/[0.07] bg-white/[0.04] text-neutral-400 hover:border-white/[0.16] hover:text-white'
                    }`}
                  >
                    <div className="text-xs font-semibold">{acct.label}</div>
                    <div className="truncate text-[10px] text-neutral-500">{acct.hint}</div>
                  </motion.button>
                ))}
              </div>
            </div>
          )}
        </div>
      </motion.div>
    </div>
  );
}
