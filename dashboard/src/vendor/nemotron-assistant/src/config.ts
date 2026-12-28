export type ModelDtype = 'q4' | 'q4f16' | 'fp16' | 'fp32' | 'q8';

export interface ModelSpec {
  id: string;
  revision: string;
  dtype: ModelDtype;
  device: 'webgpu' | 'wasm';
  label: string;
  downloadBytes: number;
  downloadLabel: string;
  license: string;
  notes: string;
}

/** Community ONNX conversion used by the Transformers.js examples. */
export const NEMOTRON_MODEL: ModelSpec = {
  id: 'onnx-community/NVIDIA-Nemotron-3-Nano-4B-BF16-ONNX',
  revision: 'e7b8ae592fe95507bf8c5ffec6c8f2da8caae778',
  dtype: 'q4',
  device: 'webgpu',
  label: 'NVIDIA Nemotron 3 Nano 4B (q4)',
  // q4 weights + tokenizer/config files measured from the Hub on 28 Dec 2026.
  downloadBytes: 2_568_544_224,
  downloadLabel: '2.57 GB',
  license: 'NVIDIA Nemotron Open Model License',
  notes: 'English, data cutoff September 2024. Reasoning is off by default in this sandbox.',
};

/**
 * Same q4 files, different Hub repo. Kept as a config alternative after both
 * listings were confirmed to exist. The default stays on onnx-community.
 */
export const NEMOTRON_MIRROR: ModelSpec = {
  ...NEMOTRON_MODEL,
  id: 'John-Williams-ATL/NVIDIA-Nemotron-3-Nano-4B-BF16-ONNX',
  revision: '51b3eaaa421fc9b42d5a33845b00ac3a84d232ae',
};

/** Small ONNX model for pipeline checks when a 2.5 GB download is impractical. */
export const FALLBACK_MODEL: ModelSpec = {
  id: 'onnx-community/Qwen2.5-0.5B-Instruct',
  revision: '22942cb7d7ba4cc81bb4673549ca4d4614469b5e',
  dtype: 'q4',
  device: 'webgpu',
  label: 'Qwen2.5 0.5B Instruct (q4, fallback)',
  downloadBytes: 793_197_262,
  downloadLabel: '793 MB',
  license: 'Apache-2.0',
  notes: 'Lightweight fallback. WebGPU when available, otherwise WASM.',
};

export const CACHE_NAME = 'transformers-cache';

export const DEFAULT_MAX_NEW_TOKENS = 256;

export function resolveModelSpec(search = ''): ModelSpec {
  const params = new URLSearchParams(search.startsWith('?') ? search.slice(1) : search);
  const requested = params.get('model');
  if (requested === 'fallback') return FALLBACK_MODEL;
  if (requested === 'mirror') return NEMOTRON_MIRROR;
  if (requested && requested.includes('/')) {
    return {
      ...NEMOTRON_MODEL,
      id: requested,
      revision: params.get('revision') ?? 'main',
      dtype: (params.get('dtype') as ModelDtype | null) ?? NEMOTRON_MODEL.dtype,
      label: requested,
      downloadLabel: 'unknown size',
      downloadBytes: 0,
    };
  }
  return NEMOTRON_MODEL;
}
