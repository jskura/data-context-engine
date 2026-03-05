// Cache manager using chrome.storage.session

interface CacheEntry<T = any> {
  data: T;
  timestamp: number;
  ttl: number;
}

export class CacheManager {
  async get<T>(key: string): Promise<T | null> {
    const result = await chrome.storage.session.get(key);
    const entry = result[key] as CacheEntry<T> | undefined;
    if (!entry) return null;
    if (Date.now() - entry.timestamp > entry.ttl) {
      await chrome.storage.session.remove(key);
      return null;
    }
    return entry.data;
  }

  async set<T>(key: string, data: T, ttl: number): Promise<void> {
    await chrome.storage.session.set({
      [key]: { data, timestamp: Date.now(), ttl },
    });
  }

  async cleanup(): Promise<void> {
    const all = await chrome.storage.session.get(null);
    const expired: string[] = [];
    for (const [key, value] of Object.entries(all)) {
      const entry = value as CacheEntry;
      if (entry.timestamp && Date.now() - entry.timestamp > entry.ttl) {
        expired.push(key);
      }
    }
    if (expired.length > 0) {
      await chrome.storage.session.remove(expired);
    }
  }
}
