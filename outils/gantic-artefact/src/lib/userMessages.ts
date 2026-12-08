/**
 * Decoupled channel for user-facing messages raised outside React (storage
 * adapter, downloads). The store registers the real sink (its toast) once it
 * exists; messages raised before that are queued.
 */
type Sink = (message: string) => void;

let sink: Sink | null = null;
const queue: string[] = [];

export function setMessageSink(fn: Sink) {
  sink = fn;
  while (queue.length) fn(queue.shift()!);
}

export function showMessage(message: string) {
  if (sink) sink(message);
  else queue.push(message);
}
