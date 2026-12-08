import { create } from 'zustand';

/**
 * In-app replacements for window.confirm / window.prompt, which a sandboxed
 * claude.ai artifact iframe ignores or refuses. Requests are queued and shown
 * one at a time by <DialogHost />.
 */
export interface DialogRequest {
  id: number;
  kind: 'confirm' | 'text';
  message: string;
  defaultValue: string;
  confirmLabel: string;
  danger: boolean;
  resolve: (value: boolean | string | null) => void;
}

interface DialogState {
  queue: DialogRequest[];
}

export const useDialogStore = create<DialogState>(() => ({ queue: [] }));

let counter = 0;

function enqueue(req: Omit<DialogRequest, 'id' | 'resolve'>): Promise<boolean | string | null> {
  return new Promise((resolve) => {
    const request: DialogRequest = { ...req, id: ++counter, resolve };
    useDialogStore.setState((s) => ({ queue: [...s.queue, request] }));
  });
}

export function settleDialog(id: number, value: boolean | string | null) {
  const req = useDialogStore.getState().queue.find((r) => r.id === id);
  if (!req) return;
  useDialogStore.setState((s) => ({ queue: s.queue.filter((r) => r.id !== id) }));
  req.resolve(value);
}

export async function askConfirm(
  message: string,
  opts: { confirmLabel?: string; danger?: boolean } = {},
): Promise<boolean> {
  const result = await enqueue({
    kind: 'confirm',
    message,
    defaultValue: '',
    confirmLabel: opts.confirmLabel ?? 'OK',
    danger: opts.danger ?? false,
  });
  return result === true;
}

/** Resolves to the entered text, or null if cancelled. */
export async function askText(
  message: string,
  defaultValue = '',
  opts: { confirmLabel?: string } = {},
): Promise<string | null> {
  const result = await enqueue({
    kind: 'text',
    message,
    defaultValue,
    confirmLabel: opts.confirmLabel ?? 'OK',
    danger: false,
  });
  return typeof result === 'string' ? result : null;
}
