export type CapabilityTier = 'webgpu-ok' | 'webgpu-unknown' | 'no-webgpu';

export interface CapabilityReport {
  tier: CapabilityTier;
  webgpuApi: boolean;
  adapter: boolean;
  adapterLabel: string | null;
  maxBufferSize: number | null;
  storageQuotaBytes: number | null;
  storageUsageBytes: number | null;
  deviceMemoryGb: number | null;
  reasons: string[];
}

interface GpuLike {
  requestAdapter: () => Promise<GpuAdapterLike | null>;
}

interface GpuAdapterLike {
  limits?: { maxBufferSize?: number };
  info?: { vendor?: string; architecture?: string; description?: string };
}

export async function detectCapabilities(
  nav: Navigator = navigator,
): Promise<CapabilityReport> {
  const reasons: string[] = [];
  const gpu = (nav as Navigator & { gpu?: GpuLike }).gpu;
  const webgpuApi = Boolean(gpu);
  let adapter: GpuAdapterLike | null = null;

  if (!webgpuApi) {
    reasons.push('This browser does not expose navigator.gpu.');
  } else {
    try {
      adapter = (await gpu!.requestAdapter()) ?? null;
      if (!adapter) {
        reasons.push('WebGPU is present, but no GPU adapter was returned.');
      }
    } catch (error) {
      reasons.push(
        error instanceof Error ? error.message : 'requestAdapter() failed.',
      );
    }
  }

  let storageQuotaBytes: number | null = null;
  let storageUsageBytes: number | null = null;
  if (nav.storage?.estimate) {
    try {
      const estimate = await nav.storage.estimate();
      storageQuotaBytes = estimate.quota ?? null;
      storageUsageBytes = estimate.usage ?? null;
    } catch {
      reasons.push('Storage quota could not be read.');
    }
  }

  const deviceMemoryGb =
    'deviceMemory' in nav && typeof (nav as Navigator & { deviceMemory?: number }).deviceMemory === 'number'
      ? ((nav as Navigator & { deviceMemory?: number }).deviceMemory ?? null)
      : null;

  const info = adapter?.info;
  const adapterLabel = adapter
    ? [info?.vendor, info?.architecture, info?.description].filter(Boolean).join(' · ') ||
      'WebGPU adapter'
    : null;

  let tier: CapabilityTier = 'no-webgpu';
  if (adapter) {
    tier = 'webgpu-ok';
  } else if (webgpuApi) {
    tier = 'webgpu-unknown';
  }

  return {
    tier,
    webgpuApi,
    adapter: Boolean(adapter),
    adapterLabel,
    maxBufferSize: adapter?.limits?.maxBufferSize ?? null,
    storageQuotaBytes,
    storageUsageBytes,
    deviceMemoryGb,
    reasons,
  };
}

export function canOfferLocalModel(report: CapabilityReport): boolean {
  return report.tier === 'webgpu-ok';
}
