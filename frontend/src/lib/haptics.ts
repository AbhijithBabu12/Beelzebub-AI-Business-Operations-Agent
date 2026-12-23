export type HapticKind = 'light' | 'medium' | 'success' | 'error';

const PATTERNS: Record<HapticKind, number | number[]> = {
  light: 10,
  medium: 18,
  success: [12, 30, 18],
  error: [24, 30, 24],
};

export function triggerHaptic(kind: HapticKind): void {
  if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
    try {
      navigator.vibrate(PATTERNS[kind]);
    } catch {
      // Ignore on unsupported browsers
    }
  }
}
