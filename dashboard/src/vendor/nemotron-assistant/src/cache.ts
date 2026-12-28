import { CACHE_NAME } from './config';

export interface CacheClearResult {
  deleted: boolean;
  bytesBefore: number | null;
}

async function cacheBytes(cacheName: string): Promise<number | null> {
  if (!('caches' in globalThis)) return null;
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  let total = 0;
  for (const request of keys) {
    const response = await cache.match(request);
    if (!response) continue;
    const length = response.headers.get('content-length');
    if (length) {
      total += Number(length);
      continue;
    }
    const buffer = await response.clone().arrayBuffer();
    total += buffer.byteLength;
  }
  return total;
}

export async function measureModelCache(): Promise<number | null> {
  try {
    return await cacheBytes(CACHE_NAME);
  } catch {
    return null;
  }
}

export async function clearModelCache(): Promise<CacheClearResult> {
  if (!('caches' in globalThis)) {
    return { deleted: false, bytesBefore: null };
  }
  const bytesBefore = await measureModelCache();
  const deleted = await caches.delete(CACHE_NAME);
  return { deleted, bytesBefore };
}
