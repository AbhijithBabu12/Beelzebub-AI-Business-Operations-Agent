import type { ReactNode } from 'react';
import { Check, Loader2 } from 'lucide-react';
import { AnimatePresence, motion, useReducedMotion, type HTMLMotionProps } from 'motion/react';

export type MotionButtonVariant =
  | 'primary'
  | 'secondary'
  | 'warning'
  | 'danger'
  | 'ghost';

export type MotionButtonSize = 'xs' | 'sm' | 'md';

interface MotionButtonProps extends Omit<HTMLMotionProps<'button'>, 'children'> {
  variant?: MotionButtonVariant;
  size?: MotionButtonSize;
  status?: 'idle' | 'loading' | 'success';
  icon?: ReactNode;
  children: ReactNode;
}

const VARIANT_CLASSES: Record<MotionButtonVariant, string> = {
  primary:
    'bg-[#4ade80] text-[#09120c] hover:bg-[#5ee890] shadow-[0_1px_0_0_rgba(255,255,255,0.25)_inset,0_6px_18px_-6px_rgba(74,222,128,0.45)]',
  secondary:
    'border border-white/[0.1] bg-white/[0.06] text-white hover:border-white/[0.22] hover:bg-white/[0.11]',
  warning:
    'border border-[#facc15]/35 bg-[#facc15]/15 text-[#facc15] hover:border-[#facc15]/55 hover:bg-[#facc15]/22',
  danger:
    'border border-rose-500/35 bg-rose-500/12 text-rose-300 hover:border-rose-400/55 hover:bg-rose-500/20',
  ghost:
    'border border-white/[0.08] bg-white/[0.04] text-neutral-300 hover:border-white/[0.2] hover:text-white',
};

const SIZE_CLASSES: Record<MotionButtonSize, string> = {
  xs: 'px-3 py-1.5 text-xs',
  sm: 'px-3.5 py-2 text-xs',
  md: 'px-4.5 py-2.5 text-sm',
};

const PRESS_SPRING = { type: 'spring' as const, stiffness: 460, damping: 32 };

export function MotionButton({
  variant = 'secondary',
  size = 'sm',
  status = 'idle',
  icon,
  children,
  className = '',
  disabled,
  ...rest
}: MotionButtonProps) {
  const reduceMotion = useReducedMotion();
  const isDisabled = Boolean(disabled || status === 'loading');

  return (
    <motion.button
      whileHover={reduceMotion || isDisabled ? undefined : { y: -1 }}
      whileTap={reduceMotion || isDisabled ? undefined : { scale: 0.96 }}
      transition={PRESS_SPRING}
      disabled={isDisabled}
      className={`beelzebub-focus inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-full font-semibold transition-[color,background-color,border-color,box-shadow] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] disabled:cursor-not-allowed disabled:opacity-55 ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...rest}
    >
      {(icon || status !== 'idle') && (
        <span className="relative inline-flex size-3.5 shrink-0 items-center justify-center">
          <AnimatePresence mode="wait" initial={false}>
            {status === 'loading' ? (
              <motion.span
                key="loading"
                initial={{ opacity: 0, scale: 0.85 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.85 }}
                transition={{ duration: 0.14, ease: [0.16, 1, 0.3, 1] }}
                className="inline-flex"
              >
                <Loader2 className="size-3.5 animate-spin" />
              </motion.span>
            ) : status === 'success' ? (
              <motion.span
                key="success"
                initial={{ opacity: 0, scale: 0.85 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.85 }}
                transition={{ duration: 0.16, ease: [0.16, 1, 0.3, 1] }}
                className="inline-flex"
              >
                <Check className="size-3.5" />
              </motion.span>
            ) : (
              <motion.span
                key="idle"
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.9 }}
                transition={{ duration: 0.14, ease: [0.16, 1, 0.3, 1] }}
                className="inline-flex"
              >
                {icon}
              </motion.span>
            )}
          </AnimatePresence>
        </span>
      )}
      <span>{children}</span>
    </motion.button>
  );
}
