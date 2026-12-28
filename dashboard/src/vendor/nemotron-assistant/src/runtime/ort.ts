import { env } from '@huggingface/transformers';

export type OrtDevice = 'webgpu' | 'wasm';

export function configureOrtRuntime(_device: OrtDevice): void {
  env.allowLocalModels = false;
  env.allowRemoteModels = true;
  env.useBrowserCache = true;
  // Keep the factory on this origin. The default cache path rewrites the .mjs
  // to a blob: URL, and CSP script-src 'self' blocks import(blob:...).
  // Transformers.js 4.3.2 loads the asyncify factory for both WebGPU and WASM.
  env.useWasmCache = false;

  const wasm = env.backends.onnx?.wasm;
  if (!wasm) return;

  wasm.wasmPaths = {
    mjs: new URL('/ort/ort-wasm-simd-threaded.asyncify.mjs', self.location.origin).href,
    wasm: new URL('/ort/ort-wasm-simd-threaded.asyncify.wasm', self.location.origin).href,
  };
}
