import { create } from 'zustand';
import type { StateStorage } from 'zustand/middleware';
import { errorCode, errorMessage, getCapability, hasClaudeRuntime } from './claudeRuntime';
import { showMessage } from './userMessages';

/**
 * Zustand persist storage backed by the claude.ai artifact database.
 *
 * Layout (one JSON document each, read by external tools as-is):
 *   projects/<projectId>  { project, tasks, updatedAt }      (a Gantic export shape)
 *   gantic/templates      { templates, updatedAt }
 *   gantic/meta           { version, settings, projectIds, updatedAt }
 *
 * Safety rules:
 *   - nothing is written until the initial read succeeded AND the store has
 *     finished hydrating (markStorageHydrated);
 *   - a failed initial read switches the session to read-only (never writes);
 *   - writes are debounced, diffed per document against the last persisted
 *     version, and run strictly one at a time.
 *
 * Outside claude.ai (no window.claude) or when the db capability is
 * unavailable, falls back to localStorage under the original key.
 */

export type StorageMode = 'pending' | 'db' | 'local' | 'local-fallback' | 'readonly' | 'stopped';

export const useStorageStatus = create<{ mode: StorageMode }>(() => ({ mode: 'pending' }));

function setMode(mode: StorageMode) {
  useStorageStatus.setState({ mode });
}
function getMode(): StorageMode {
  return useStorageStatus.getState().mode;
}

type Json = Record<string, unknown>;

interface DocSnapshot {
  exists: boolean;
  data(): Json | undefined;
}
interface DocRef {
  get(): Promise<DocSnapshot>;
  set(data: Json): Promise<unknown>;
  update(data: Json): Promise<unknown>;
  delete(): Promise<unknown>;
}
interface CollectionSnapshot {
  docs: { id: string; exists?: boolean; data(): Json | undefined }[];
}
interface CollectionRef {
  get(): Promise<CollectionSnapshot>;
}
interface ClaudeDb {
  doc(path: string): DocRef;
  collection(path: string): CollectionRef;
}

const META_PATH = 'gantic/meta';
const TEMPLATES_PATH = 'gantic/templates';
const PROJECTS_COLLECTION = 'projects';
const MAX_DOC_BYTES = 250 * 1024;
const DEBOUNCE_MS = 800;
const RETRY_AFTER_FAILURE_MS = 10_000;
const SEGMENT_RE = /^[A-Za-z0-9_\-.~:@+]+$/;

let db: ClaudeDb | null = null;
let readSucceeded = false;
let hydrated = false;

/** Canonical JSON (sorted keys) of the last body known to be in the db, per path. */
const persisted = new Map<string, string>();
/** Paths currently over the size limit (to toast once, not on every edit). */
const oversized = new Set<string>();

let pendingValue: string | null = null;
let lastValue: string | null = null;
let debounceTimer: ReturnType<typeof setTimeout> | null = null;
let retryTimer: ReturnType<typeof setTimeout> | null = null;
let flushing: Promise<void> | null = null;
let failureNotified = false;

const isObject = (v: unknown): v is Json => typeof v === 'object' && v !== null && !Array.isArray(v);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function canonical(value: unknown): string {
  return JSON.stringify(value, (_key, v) =>
    isObject(v)
      ? Object.keys(v)
          .sort()
          .reduce<Json>((acc, k) => {
            acc[k] = v[k];
            return acc;
          }, {})
      : v,
  );
}

function withoutUpdatedAt(body: Json): Json {
  const { updatedAt: _updatedAt, ...rest } = body;
  return rest;
}

function byteLength(s: string): number {
  return new TextEncoder().encode(s).length;
}

function safeLocalGet(name: string): string | null {
  try {
    return localStorage.getItem(name);
  } catch {
    return null;
  }
}

function safeLocalSet(name: string, value: string) {
  try {
    localStorage.setItem(name, value);
  } catch {
    // Storage full or blocked: nothing more we can do in local mode.
  }
}

async function withReadRetry<T>(op: () => Promise<T>): Promise<T> {
  try {
    return await op();
  } catch (err) {
    const code = errorCode(err);
    if (code === 'unavailable' || !['invalid_argument', 'resource_exhausted', 'quota_exceeded', 'revoked', 'not_granted'].includes(code)) {
      await sleep(200 + Math.random() * 600);
      return op();
    }
    throw err;
  }
}

// ---------------------------------------------------------------------------
// Read

/** Fills fields the UI relies on, so a document edited from outside cannot
 * crash rendering. Never drops data. */
function normalizeTask(raw: unknown, projectId: string): Json | null {
  if (!isObject(raw)) return null;
  return {
    parentId: null,
    order: 0,
    progress: 0,
    assignee: '',
    color: '#4f7cff',
    isMilestone: false,
    collapsed: false,
    dependencies: [],
    dependencyTypes: {},
    description: '',
    attachments: [],
    status: 'not_started',
    priority: 'medium',
    locked: false,
    customFields: {},
    ...raw,
    projectId,
  };
}

function normalizeProject(raw: Json, id: string): Json {
  return {
    color: '#4f7cff',
    createdAt: 0,
    members: [],
    holidays: [],
    pinned: false,
    archived: false,
    customFieldDefs: [],
    useWorkingDays: false,
    ...raw,
    noteTabs:
      Array.isArray(raw.noteTabs) && raw.noteTabs.length > 0
        ? raw.noteTabs
        : [{ id: `notes-${id}`, title: 'Notes', content: '', color: 'yellow' }],
    name: typeof raw.name === 'string' ? raw.name : 'Untitled project',
    id,
  };
}

async function readAll(database: ClaudeDb): Promise<string | null> {
  const [metaSnap, templatesSnap, projectsSnap] = await Promise.all([
    withReadRetry(() => database.doc(META_PATH).get()),
    withReadRetry(() => database.doc(TEMPLATES_PATH).get()),
    withReadRetry(() => database.collection(PROJECTS_COLLECTION).get()),
  ]);

  const projectDocs = new Map<string, Json>();
  for (const d of projectsSnap.docs) {
    if (d.exists === false) continue;
    const data = d.data();
    // Leave malformed documents alone: not loaded, never overwritten or deleted.
    if (!isObject(data) || !isObject(data.project)) continue;
    projectDocs.set(d.id, data);
  }

  const meta = metaSnap.exists ? metaSnap.data() : undefined;
  const templatesDoc = templatesSnap.exists ? templatesSnap.data() : undefined;

  // Empty database: let the app start from its default state.
  if (!isObject(meta) && !isObject(templatesDoc) && projectDocs.size === 0) return null;

  // Order: meta.projectIds first, then any project document not listed there
  // (e.g. written from outside), oldest first.
  const listed = isObject(meta) && Array.isArray(meta.projectIds) ? (meta.projectIds as unknown[]) : [];
  const orderedIds = listed.filter((id): id is string => typeof id === 'string' && projectDocs.has(id));
  const extras = [...projectDocs.keys()]
    .filter((id) => !orderedIds.includes(id))
    .sort((a, b) => Number(projectDocs.get(a)!.updatedAt ?? 0) - Number(projectDocs.get(b)!.updatedAt ?? 0));

  const projects: Json[] = [];
  const tasks: Json[] = [];
  for (const id of [...new Set([...orderedIds, ...extras])]) {
    const doc = projectDocs.get(id)!;
    projects.push(normalizeProject(doc.project as Json, id));
    for (const t of Array.isArray(doc.tasks) ? doc.tasks : []) {
      const task = normalizeTask(t, id);
      if (task) tasks.push(task);
    }
    persisted.set(`${PROJECTS_COLLECTION}/${id}`, canonical(withoutUpdatedAt(doc)));
  }

  const templates = isObject(templatesDoc) && Array.isArray(templatesDoc.templates) ? templatesDoc.templates : [];
  if (isObject(templatesDoc)) persisted.set(TEMPLATES_PATH, canonical(withoutUpdatedAt(templatesDoc)));

  const settings: Json = isObject(meta) && isObject(meta.settings) ? { ...meta.settings } : {};
  if (isObject(meta)) persisted.set(META_PATH, canonical(withoutUpdatedAt(meta)));

  const projectIds = new Set(projects.map((p) => p.id));
  if (typeof settings.activeProjectId !== 'string' || !projectIds.has(settings.activeProjectId)) {
    settings.activeProjectId = (projects[0]?.id as string | undefined) ?? null;
  }

  // Without meta the stored version is unknown: report 0 so the store's own
  // migrate() backfills defaults.
  const version = isObject(meta) && typeof meta.version === 'number' ? meta.version : 0;

  return JSON.stringify({ state: { ...settings, projects, tasks, templates }, version });
}

// ---------------------------------------------------------------------------
// Write

type WriteOutcome = 'ok' | 'failed' | 'stopped';

async function runWrite(op: () => Promise<unknown>, label: string): Promise<WriteOutcome> {
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      await op();
      return 'ok';
    } catch (err) {
      const code = errorCode(err);
      if (code === 'revoked' || code === 'not_granted') {
        setMode('stopped');
        return 'stopped';
      }
      if (code === 'invalid_argument' || code === 'resource_exhausted' || code === 'quota_exceeded') {
        showMessage(`Could not save ${label}: ${errorMessage(err)}`);
        return 'failed';
      }
      // 'unavailable' and anything unknown: retry once after a short random delay.
      if (attempt === 0) {
        await sleep(300 + Math.random() * 900);
        continue;
      }
      if (!failureNotified) {
        failureNotified = true;
        showMessage('Some changes could not be saved yet — retrying shortly');
      }
      return 'failed';
    }
  }
  return 'failed';
}

function stripAttachmentContent(task: Json): Json {
  if (!Array.isArray(task.attachments)) return task;
  return {
    ...task,
    // Only metadata goes to the db; file contents stay in this browser's IndexedDB.
    attachments: task.attachments.filter(isObject).map((a) => ({
      id: a.id,
      name: a.name,
      mimeType: a.mimeType,
      size: a.size,
      addedAt: a.addedAt,
    })),
  };
}

function buildDocuments(value: string): { docs: [string, Json, string][]; projectPaths: Set<string> } | null {
  let parsed: { state?: Json; version?: number };
  try {
    parsed = JSON.parse(value);
  } catch {
    return null;
  }
  if (!isObject(parsed.state)) return null;
  const { projects: rawProjects, tasks: rawTasks, templates, ...settings } = parsed.state;
  const projects = Array.isArray(rawProjects) ? rawProjects.filter(isObject) : [];
  const tasks = Array.isArray(rawTasks) ? rawTasks.filter(isObject) : [];

  const tasksByProject = new Map<unknown, Json[]>();
  for (const t of tasks) {
    const list = tasksByProject.get(t.projectId) ?? [];
    list.push(stripAttachmentContent(t));
    tasksByProject.set(t.projectId, list);
  }

  const docs: [string, Json, string][] = [];
  const projectPaths = new Set<string>();
  for (const project of projects) {
    const name = typeof project.name === 'string' ? project.name : 'project';
    if (typeof project.id !== 'string' || !SEGMENT_RE.test(project.id)) {
      showMessage(`Project "${name}" cannot be saved: unsupported id`);
      continue;
    }
    const path = `${PROJECTS_COLLECTION}/${project.id}`;
    projectPaths.add(path);
    docs.push([path, { project, tasks: tasksByProject.get(project.id) ?? [] }, `project "${name}"`]);
  }
  docs.push([TEMPLATES_PATH, { templates: Array.isArray(templates) ? templates : [] }, 'templates']);
  docs.push([
    META_PATH,
    { version: parsed.version, settings, projectIds: projects.map((p) => p.id).filter((id) => typeof id === 'string') },
    'settings',
  ]);
  return { docs, projectPaths };
}

/** Writes the documents that differ from their persisted version. Returns
 * false if anything failed (to schedule a retry). */
async function writeSnapshot(database: ClaudeDb, value: string): Promise<boolean> {
  const built = buildDocuments(value);
  if (!built) return true;
  const now = Date.now();
  let allOk = true;

  for (const [path, body, label] of built.docs) {
    const key = canonical(body);
    if (persisted.get(path) === key) {
      oversized.delete(path);
      continue;
    }
    const full = { ...body, updatedAt: now };
    const bytes = byteLength(JSON.stringify(full));
    if (bytes > MAX_DOC_BYTES) {
      if (!oversized.has(path)) {
        oversized.add(path);
        showMessage(
          `Not saved: ${label} is too large (${Math.round(bytes / 1024)} KiB, limit 250 KiB). Remove content to resume saving it.`,
        );
      }
      continue;
    }
    oversized.delete(path);
    const outcome = await runWrite(() => database.doc(path).set(full), label);
    if (outcome === 'stopped') return true;
    if (outcome === 'ok') persisted.set(path, key);
    else allOk = false;
  }

  // Projects that disappeared from the state.
  for (const path of [...persisted.keys()]) {
    if (!path.startsWith(`${PROJECTS_COLLECTION}/`) || built.projectPaths.has(path)) continue;
    const outcome = await runWrite(() => database.doc(path).delete(), 'a deleted project');
    if (outcome === 'stopped') return true;
    if (outcome === 'ok') persisted.delete(path);
    else allOk = false;
  }

  if (allOk) failureNotified = false;
  return allOk;
}

function flushNow(): Promise<void> {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
    debounceTimer = null;
  }
  if (flushing) return flushing;
  flushing = (async () => {
    while (pendingValue !== null && getMode() === 'db' && db) {
      const value = pendingValue;
      pendingValue = null;
      const ok = await writeSnapshot(db, value);
      if (!ok && pendingValue === null && getMode() === 'db') {
        if (retryTimer) clearTimeout(retryTimer);
        retryTimer = setTimeout(() => {
          retryTimer = null;
          if (pendingValue === null && lastValue !== null) {
            pendingValue = lastValue;
            void flushNow();
          }
        }, RETRY_AFTER_FAILURE_MS);
      }
    }
  })().finally(() => {
    flushing = null;
  });
  return flushing;
}

function scheduleFlush() {
  if (debounceTimer) clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => {
    debounceTimer = null;
    void flushNow();
  }, DEBOUNCE_MS);
}

if (typeof document !== 'undefined') {
  // Don't sit on a debounced write when the page is being hidden or closed.
  const flushIfPending = () => {
    if (pendingValue !== null) void flushNow();
  };
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushIfPending();
  });
  window.addEventListener('pagehide', flushIfPending);
}

/** Called by the store once zustand has applied the hydrated state. Until
 * then every setItem is ignored, so the default state can never overwrite
 * saved data. */
export function markStorageHydrated() {
  hydrated = true;
}

export const claudeDbStorage: StateStorage = {
  getItem: async (name) => {
    if (!hasClaudeRuntime()) {
      setMode('local');
      readSucceeded = true;
      return safeLocalGet(name);
    }

    const database = await getCapability<ClaudeDb>('db');
    if (!database) {
      setMode('local-fallback');
      readSucceeded = true;
      return safeLocalGet(name);
    }

    db = database;
    try {
      const value = await readAll(database);
      readSucceeded = true;
      setMode('db');
      return value;
    } catch {
      // Never write over data we could not read.
      setMode('readonly');
      return null;
    }
  },

  setItem: async (name, value) => {
    if (!hydrated || !readSucceeded) return;
    const mode = getMode();
    if (mode === 'local' || mode === 'local-fallback') {
      safeLocalSet(name, value);
      return;
    }
    if (mode !== 'db') return; // pending, readonly, stopped
    pendingValue = value;
    lastValue = value;
    scheduleFlush();
  },

  removeItem: async () => {
    // Intentionally a no-op: data is only ever removed document by document.
  },
};
