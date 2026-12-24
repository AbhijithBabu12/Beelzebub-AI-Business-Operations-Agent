import { AlertCircle, CheckCircle2 } from 'lucide-react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';

export interface ToastMessage {
  id: number;
  kind: 'success' | 'error';
  text: string;
}

export function Toast({ toast }: { toast: ToastMessage | null }) {
  const reduceMotion = useReducedMotion();

  return (
    <div className="pointer-events-none fixed right-6 bottom-6 z-50">
      <AnimatePresence mode="popLayout">
        {toast && (
          <motion.div
            key={toast.id}
            layout="position"
            initial={reduceMotion ? { opacity: 0 } : { opacity: 0, y: 12, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={reduceMotion ? { opacity: 0 } : { opacity: 0, y: 10, scale: 0.96 }}
            transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            className="pointer-events-auto flex items-center gap-2.5 rounded-full border border-white/[0.12] bg-[#181818]/95 px-4 py-2.5 text-sm font-medium text-white shadow-[0_12px_32px_rgba(0,0,0,0.6)] backdrop-blur-xl"
          >
            {toast.kind === 'success' ? (
              <CheckCircle2 className="size-4 text-[#4ade80]" />
            ) : (
              <AlertCircle className="size-4 text-rose-400" />
            )}
            <span>{toast.text}</span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
