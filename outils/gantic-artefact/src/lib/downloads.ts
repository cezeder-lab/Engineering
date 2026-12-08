import { errorCode, errorMessage, getCapability, hasClaudeRuntime } from './claudeRuntime';
import { showMessage } from './userMessages';

interface DownloadsCapability {
  save: (file: { filename: string; data: string | Blob | ArrayBuffer }) => Promise<unknown>;
}

function anchorDownload(filename: string, data: string | Blob | ArrayBuffer) {
  const blob = data instanceof Blob ? data : new Blob([data]);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Saves a file for the user. Inside claude.ai the sandboxed page cannot start
 * downloads itself, so this goes through the `downloads` capability; outside
 * claude.ai (no `window.claude`) it falls back to a classic anchor download.
 * Call it from the click handler that triggers the download.
 */
export async function saveFile(filename: string, data: string | Blob | ArrayBuffer): Promise<void> {
  if (!hasClaudeRuntime()) {
    try {
      anchorDownload(filename, data);
    } catch {
      showMessage('Download unavailable here');
    }
    return;
  }

  const downloads = await getCapability<DownloadsCapability>('downloads');
  if (!downloads) {
    showMessage('Download unavailable here');
    return;
  }

  try {
    await downloads.save({ filename, data });
  } catch (err) {
    const code = errorCode(err);
    if (code === 'declined') return;
    if (code === 'rejected_extension') {
      showMessage(`This file type can't be downloaded here (${filename})`);
    } else if (code === 'rate_limited') {
      showMessage('Too many downloads — try again in a moment');
    } else if (code === 'unavailable') {
      showMessage('Download unavailable here');
    } else {
      showMessage(`Download failed: ${errorMessage(err)}`);
    }
  }
}
