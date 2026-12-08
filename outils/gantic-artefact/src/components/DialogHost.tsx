import { useState } from 'react';
import { settleDialog, useDialogStore, type DialogRequest } from '../lib/dialogs';

export function DialogHost() {
  const current = useDialogStore((s) => s.queue[0]);
  if (!current) return null;
  return <DialogBox key={current.id} request={current} />;
}

function DialogBox({ request }: { request: DialogRequest }) {
  const [value, setValue] = useState(request.defaultValue);
  const isText = request.kind === 'text';

  const cancel = () => settleDialog(request.id, isText ? null : false);
  const accept = () => settleDialog(request.id, isText ? value : true);

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/20"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) cancel();
      }}
      // Keep keys inside the dialog: the app's global shortcuts (Delete,
      // Escape, Ctrl+Z…) listen on window and must not fire behind it.
      onKeyDown={(e) => {
        e.stopPropagation();
        if (e.key === 'Escape') {
          e.preventDefault();
          cancel();
        } else if (e.key === 'Enter') {
          e.preventDefault();
          accept();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={request.message}
        className="w-[380px] rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 shadow-2xl"
      >
        <div className="px-5 pt-4 pb-3">
          <p className="whitespace-pre-wrap text-sm text-gray-700 dark:text-gray-200">{request.message}</p>
          {isText && (
            <input
              autoFocus
              value={value}
              onChange={(e) => setValue(e.target.value)}
              onFocus={(e) => e.target.select()}
              className="mt-3 w-full rounded-md border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 px-2.5 py-1.5 text-sm text-gray-800 dark:text-gray-100 outline-none focus:border-blue-300 focus:ring-1 focus:ring-blue-300"
            />
          )}
        </div>
        <div className="flex justify-end gap-2 border-t border-gray-100 dark:border-gray-700 px-5 py-3">
          <button
            onClick={cancel}
            className="rounded-md border border-gray-200 dark:border-gray-700 px-3 py-1.5 text-sm font-medium text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700"
          >
            Cancel
          </button>
          <button
            autoFocus={!isText}
            onClick={accept}
            className={
              request.danger
                ? 'rounded-md bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700'
                : 'rounded-md bg-[#4f7cff] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#3d68f0]'
            }
          >
            {request.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
