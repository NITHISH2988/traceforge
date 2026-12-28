import {
  InterruptableStoppingCriteria,
  pipeline,
  TextStreamer,
  type TextGenerationPipeline,
} from '@huggingface/transformers';
import type { LoadProgress } from '../providers/types';
import type { InferenceBackend } from './handler';
import type { RuntimeModelConfig, WorkerRequest } from './protocol';
import { configureOrtRuntime } from '../runtime/ort';
import { isAbortLikeError } from '../errors';

function configureRuntime(device: RuntimeModelConfig['device']): void {
  configureOrtRuntime(device);
}

export function createTransformersBackend(): InferenceBackend {
  configureRuntime('webgpu');

  let generator: TextGenerationPipeline | null = null;
  let stopper: InterruptableStoppingCriteria | null = null;
  let aborting = false;

  return {
    async load(config: RuntimeModelConfig, onProgress: (progress: LoadProgress) => void) {
      if (generator) {
        await generator.dispose();
        generator = null;
      }

      const progress_callback = (event: LoadProgress) => {
        onProgress({
          status: event.status,
          file: event.file,
          loaded: event.loaded,
          total: event.total,
          progress: event.progress,
        });
      };

      configureRuntime(config.device);
      try {
        generator = await pipeline('text-generation', config.id, {
          device: config.device,
          dtype: config.dtype,
          revision: config.revision,
          progress_callback,
        });
      } catch (error) {
        const canFallback =
          config.device === 'webgpu' && config.id.includes('Qwen2.5-0.5B-Instruct');
        if (!canFallback) throw error;
        configureRuntime('wasm');
        generator = await pipeline('text-generation', config.id, {
          device: 'wasm',
          dtype: config.dtype,
          revision: config.revision,
          progress_callback,
        });
      }
    },

    async generate(
      request: Extract<WorkerRequest, { type: 'generate' }>,
      onToken: (text: string) => void,
    ) {
      if (!generator) {
        throw new Error('Model is not loaded.');
      }

      stopper = new InterruptableStoppingCriteria();
      aborting = false;
      let tokenEvents = 0;
      const streamer = new TextStreamer(generator.tokenizer, {
        skip_prompt: true,
        skip_special_tokens: true,
        callback_function: (text: string) => {
          tokenEvents += 1;
          onToken(text);
        },
      });

      const system = request.reasoning
        ? 'You are a helpful assistant.'
        : 'You are a helpful assistant. /no_think';

      const originalError = console.error;
      console.error = (...args: unknown[]) => {
        const text = args.map(String).join(' ');
        if (aborting && isAbortLikeError(text)) return;
        originalError.apply(console, args);
      };

      try {
        await generator(
          [
            { role: 'system', content: system },
            { role: 'user', content: request.prompt },
          ],
          {
            max_new_tokens: request.maxNewTokens,
            temperature: request.temperature,
            top_p: request.topP,
            do_sample: request.temperature > 0,
            streamer,
            stopping_criteria: stopper,
          },
        );
      } catch (error) {
        if (aborting || isAbortLikeError(error)) {
          return { tokenEvents };
        }
        throw error;
      } finally {
        console.error = originalError;
      }

      return { tokenEvents };
    },

    abort() {
      aborting = true;
      stopper?.interrupt();
    },

    async unload() {
      stopper?.interrupt();
      stopper = null;
      if (generator) {
        await generator.dispose();
        generator = null;
      }
    },
  };
}
