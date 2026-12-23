import { useState, type FormEvent } from 'react';
import { ArrowRight, Lock, Mail, ShieldCheck } from 'lucide-react';
import { motion } from 'motion/react';
import Aurora from './reactbits/Aurora/Aurora';
import BlurText from './reactbits/BlurText/BlurText';
import DotField from './reactbits/DotField/DotField';
import SpotlightCard from './reactbits/SpotlightCard/SpotlightCard';
import { triggerHaptic } from '../lib/haptics';

interface LoginScreenProps {
  onLogin: (email: string, password: string) => Promise<void>;
}

const DEMO_ACCOUNTS = [
  { label: 'Owner', email: 'owner@gulfspark.ae', hint: 'Full approval & execution' },
  { label: 'Manager', email: 'manager@gulfspark.ae', hint: 'Can approve POs' },
  { label: 'Staff', email: 'staff@gulfspark.ae', hint: 'Drafts only (blocked from approving)' },
];

export function LoginScreen({ onLogin }: LoginScreenProps) {
  const [email, setEmail] = useState('owner@gulfspark.ae');
  const [password, setPassword] = useState('DemoPass123!');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    triggerHaptic('medium');
    try {
      await onLogin(email, password);
      triggerHaptic('success');
    } catch (err) {
      triggerHaptic('error');
      setError(err instanceof Error ? err.message : 'Sign-in failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[#121212] px-4 py-10">
      <div className="pointer-events-none fixed inset-0 z-0">
        <DotField
          dotRadius={1.4}
          dotSpacing={26}
          pattern="grid"
          gradientFrom="#4ade80"
          gradientTo="#059669"
          glowColor="#4ade80"
          glowIntensity={0.85}
          baseOpacity={0.14}
          opacity={0.75}
          interactive
        />
      </div>

      <div className="pointer-events-none fixed inset-x-0 top-0 z-0 h-[380px]">
        <Aurora
          colorStops={['#064e3b', '#34d399', '#facc15']}
          amplitude={0.9}
          blend={0.55}
          speed={0.55}
          opacity={0.34}
          mouseInteraction={false}
        />
      </div>

      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
        className="relative z-10 w-full max-w-md"
      >
        <SpotlightCard
          theme="dark"
          spotlightColor="rgba(74, 222, 128, 0.16)"
          intensity={0.9}
          borderGlow={0.7}
          className="amicro-card rounded-3xl p-7 sm:p-8"
        >
          <div className="flex flex-col items-center text-center">
            <div className="amicro-stage mb-5 flex w-full items-center justify-center rounded-2xl px-6 py-4">
              <img
                src="/beelzebub-logo.png"
                alt="Beelzebub Logo"
                className="h-24 w-auto object-contain drop-shadow-[0_10px_24px_rgba(74,222,128,0.25)]"
              />
            </div>

            <BlurText
              text="Private AI Operations Command Center"
              delay={30}
              stepDuration={0.22}
              animateBy="words"
              direction="bottom"
              className="justify-center text-xl font-semibold tracking-[-0.019em] text-white sm:text-2xl"
            />
            <p className="mt-1.5 text-sm text-neutral-400">
              Local-first business intelligence, deterministic purchasing & human-approved execution.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-neutral-400">
                Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-neutral-500" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] py-2.5 pr-4 pl-10 text-sm text-white placeholder-neutral-500 outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-neutral-400">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-neutral-500" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.08] bg-[#0d0d0d] py-2.5 pr-4 pl-10 text-sm text-white placeholder-neutral-500 outline-none transition-colors duration-150 focus:border-[#4ade80]/60"
                />
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}

            <motion.button
              whileHover={{ scale: 1.01 }}
              whileTap={{ scale: 0.98 }}
              transition={{ type: 'spring', stiffness: 420, damping: 30 }}
              type="submit"
              disabled={submitting}
              className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#4ade80] px-4 py-2.5 text-sm font-semibold text-[#09120c] transition-colors duration-150 hover:bg-[#5ee890] disabled:cursor-not-allowed disabled:opacity-60"
            >
              <span>{submitting ? 'Signing in...' : 'Enter Workspace'}</span>
              <ArrowRight className="size-4" />
            </motion.button>
          </form>

          <div className="mt-6 border-t border-white/[0.07] pt-5">
            <div className="mb-2.5 flex items-center gap-1.5 text-xs font-medium text-neutral-400">
              <ShieldCheck className="size-3.5 text-[#facc15]" />
              <span>Quick-fill Gulf Spark Electronics demo accounts</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.label}
                  type="button"
                  title={acct.hint}
                  onClick={() => {
                    triggerHaptic('light');
                    setEmail(acct.email);
                    setPassword('DemoPass123!');
                  }}
                  className={`cursor-pointer rounded-xl border px-2.5 py-2 text-left transition-colors duration-150 ${
                    email === acct.email
                      ? 'border-[#4ade80]/40 bg-[#2a2a2a] text-white'
                      : 'border-white/[0.07] bg-white/[0.04] text-neutral-400 hover:border-white/[0.16] hover:text-white'
                  }`}
                >
                  <div className="text-xs font-semibold">{acct.label}</div>
                  <div className="truncate text-[10px] text-neutral-500">{acct.hint}</div>
                </button>
              ))}
            </div>
          </div>
        </SpotlightCard>
      </motion.div>
    </div>
  );
}
