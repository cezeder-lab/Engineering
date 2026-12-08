// Notifications are typically unavailable in a sandboxed iframe (claude.ai
// artifact): every call is guarded so a refusal never breaks the app.
export function notificationsSupported(): boolean {
  try {
    return typeof window !== 'undefined' && 'Notification' in window;
  } catch {
    return false;
  }
}

export async function requestNotificationPermission(): Promise<boolean> {
  if (!notificationsSupported()) return false;
  try {
    if (Notification.permission === 'granted') return true;
    if (Notification.permission === 'denied') return false;
    const result = await Notification.requestPermission();
    return result === 'granted';
  } catch {
    return false;
  }
}

export function notify(title: string, body: string) {
  try {
    if (!notificationsSupported() || Notification.permission !== 'granted') return;
    new Notification(title, { body });
  } catch {
    // Not allowed here — ignore.
  }
}
