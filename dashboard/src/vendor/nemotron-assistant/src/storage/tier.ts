import { FALLBACK_MODEL, NEMOTRON_MODEL, type ModelSpec } from '../config';
import { formatBytes } from '../format';

export const STORAGE_HEADROOM_BYTES = 250 * 1024 * 1024;

export type RuntimeTier = 'nemotron' | 'qwen' | 'extractive';

export interface StorageSnapshot {
  quota: number | null;
  usage: number | null;
  available: number | null;
  estimateAvailable: boolean;
  persisted: boolean | null;
}

export interface TierDecision {
  tier: RuntimeTier;
  spec: ModelSpec | null;
  requiredBytes: number;
  availableBytes: number | null;
  reason: string;
}

export function requiredBytes(modelBytes: number, headroom = STORAGE_HEADROOM_BYTES): number {
  return modelBytes + headroom;
}

export async function readStorageSnapshot(
  storage: StorageManager | undefined = globalThis.navigator?.storage,
): Promise<StorageSnapshot> {
  if (!storage?.estimate) {
    return {
      quota: null,
      usage: null,
      available: null,
      estimateAvailable: false,
      persisted: null,
    };
  }

  try {
    const estimate = await storage.estimate();
    const quota = estimate.quota ?? null;
    const usage = estimate.usage ?? null;
    const available = quota != null && usage != null ? Math.max(0, quota - usage) : null;
    return {
      quota,
      usage,
      available,
      estimateAvailable: true,
      persisted: null,
    };
  } catch {
    return {
      quota: null,
      usage: null,
      available: null,
      estimateAvailable: false,
      persisted: null,
    };
  }
}

export async function requestPersistentStorage(
  storage: StorageManager | undefined = globalThis.navigator?.storage,
): Promise<boolean | null> {
  if (!storage?.persist) return null;
  try {
    return await storage.persist();
  } catch {
    return null;
  }
}

export function chooseRuntimeTier(
  snapshot: StorageSnapshot,
  options: {
    nemotron?: ModelSpec;
    qwen?: ModelSpec;
    prefer?: RuntimeTier;
  } = {},
): TierDecision {
  const nemotron = options.nemotron ?? NEMOTRON_MODEL;
  const qwen = options.qwen ?? FALLBACK_MODEL;
  const available = snapshot.available;

  if (options.prefer === 'extractive') {
    return {
      tier: 'extractive',
      spec: null,
      requiredBytes: 0,
      availableBytes: available,
      reason: 'Extractive summary mode does not download a generator.',
    };
  }

  if (options.prefer === 'qwen') {
    return decideForModel('qwen', qwen, available);
  }

  const nemotronNeed = requiredBytes(nemotron.downloadBytes);
  if (available == null) {
    return {
      tier: 'nemotron',
      spec: nemotron,
      requiredBytes: nemotronNeed,
      availableBytes: null,
      reason: 'Storage estimate is unavailable, so the 4B download is still offered with a warning.',
    };
  }

  if (available >= nemotronNeed) {
    return {
      tier: 'nemotron',
      spec: nemotron,
      requiredBytes: nemotronNeed,
      availableBytes: available,
      reason: 'Enough free storage for Nemotron 3 Nano 4B q4 plus 250 MB headroom.',
    };
  }

  const qwenDecision = decideForModel('qwen', qwen, available);
  if (qwenDecision.tier === 'qwen') {
    return {
      ...qwenDecision,
      reason: `Only ${formatBytes(available)} is free. Nemotron needs ${formatBytes(nemotronNeed)}, so the Qwen 0.5B fallback is offered.`,
    };
  }

  return {
    tier: 'extractive',
    spec: null,
    requiredBytes: 0,
    availableBytes: available,
    reason: `Only ${formatBytes(available)} is free. Neither generator fits, so extractive summary mode is offered.`,
  };
}

function decideForModel(
  tier: 'qwen',
  spec: ModelSpec,
  available: number | null,
): TierDecision {
  const need = requiredBytes(spec.downloadBytes);
  if (available == null || available >= need) {
    return {
      tier,
      spec,
      requiredBytes: need,
      availableBytes: available,
      reason: 'Qwen 0.5B fits in the available storage.',
    };
  }
  return {
    tier: 'extractive',
    spec: null,
    requiredBytes: 0,
    availableBytes: available,
    reason: 'Not enough storage for Qwen 0.5B.',
  };
}
