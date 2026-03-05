// Per-tab debounce manager

export class DebouncerManager {
  private timers = new Map<number, ReturnType<typeof setTimeout>>();

  debounce(tabId: number, delayMs: number, fn: () => Promise<void>): void {
    const existing = this.timers.get(tabId);
    if (existing) clearTimeout(existing);

    this.timers.set(
      tabId,
      setTimeout(async () => {
        this.timers.delete(tabId);
        await fn();
      }, delayMs)
    );
  }

  clear(tabId: number): void {
    const timer = this.timers.get(tabId);
    if (timer) {
      clearTimeout(timer);
      this.timers.delete(tabId);
    }
  }
}
