import { useStorageStatus } from '../lib/claudeDbStorage';

const MESSAGES = {
  'local-fallback': { text: 'Local mode: data saved in this browser only', tone: 'info' },
  readonly: { text: 'Could not load saved data — changes will not be saved', tone: 'error' },
  stopped: { text: 'Saving stopped — access to the database was withdrawn', tone: 'error' },
} as const;

/** Discreet status pill for storage modes where data is not (or no longer)
 * saved to the artifact database. */
export function StorageBanner() {
  const mode = useStorageStatus((s) => s.mode);
  const entry = mode in MESSAGES ? MESSAGES[mode as keyof typeof MESSAGES] : null;
  if (!entry) return null;

  return (
    <div
      role="status"
      data-storage-banner={mode}
      className={
        entry.tone === 'error'
          ? 'pointer-events-none fixed bottom-3 right-3 z-[55] rounded-md border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950 px-2.5 py-1 text-xs font-medium text-red-700 dark:text-red-300 shadow-sm print:hidden'
          : 'pointer-events-none fixed bottom-3 right-3 z-[55] rounded-md border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950 px-2.5 py-1 text-xs font-medium text-amber-800 dark:text-amber-300 shadow-sm print:hidden'
      }
    >
      {entry.text}
    </div>
  );
}
