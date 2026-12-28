export function isAbortLikeError(error: unknown): boolean {
  const name = error instanceof Error ? error.name : '';
  const message = error instanceof Error ? error.message : String(error ?? '');
  return (
    name === 'AbortError' ||
    /abort/i.test(message) ||
    /mapAsync/i.test(message) ||
    /unmapped before mapping/i.test(message) ||
    /Buffer was unmapped/i.test(message) ||
    /operation was aborted/i.test(message)
  );
}

export function ignoreAbortRejections(target: EventTarget = globalThis): void {
  target.addEventListener('unhandledrejection', (event) => {
    const rejection = event as PromiseRejectionEvent;
    if (isAbortLikeError(rejection.reason)) {
      rejection.preventDefault();
    }
  });
}
