/**
 * Thin, defensive access to the claude.ai artifact runtime (`window.claude`).
 * The page may also be opened outside claude.ai, where `window.claude` does
 * not exist: every helper here degrades to "unavailable" instead of throwing.
 */
export interface ClaudeRuntime {
  use?: (name: string) => Promise<unknown>;
}

declare global {
  interface Window {
    claude?: ClaudeRuntime;
  }
}

export function hasClaudeRuntime(): boolean {
  return typeof window !== 'undefined' && typeof window.claude?.use === 'function';
}

const capabilityCache = new Map<string, Promise<unknown>>();

/** Resolves to the capability namespace, or null when unavailable (the
 * runtime may take up to ~60 s to answer null). Cached per name. */
export function getCapability<T>(name: string): Promise<T | null> {
  if (!hasClaudeRuntime()) return Promise.resolve(null);
  let pending = capabilityCache.get(name);
  if (!pending) {
    pending = (async () => {
      try {
        return (await window.claude!.use!(name)) ?? null;
      } catch {
        return null;
      }
    })();
    capabilityCache.set(name, pending);
  }
  return pending as Promise<T | null>;
}

export interface RuntimeError {
  code?: string;
  message?: string;
}

export function errorCode(err: unknown): string {
  return typeof err === 'object' && err !== null && typeof (err as RuntimeError).code === 'string'
    ? (err as RuntimeError).code!
    : 'unknown';
}

export function errorMessage(err: unknown): string {
  if (typeof err === 'object' && err !== null && typeof (err as RuntimeError).message === 'string') {
    return (err as RuntimeError).message!;
  }
  return err instanceof Error ? err.message : String(err);
}
