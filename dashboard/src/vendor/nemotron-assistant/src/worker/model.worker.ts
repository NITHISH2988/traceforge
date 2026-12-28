/// <reference lib="webworker" />

import { ignoreAbortRejections } from '../errors';
import { createTransformersBackend } from './transformers-backend';
import { createWorkerHandler } from './handler';

ignoreAbortRejections();

const handle = createWorkerHandler(createTransformersBackend(), (message) => {
  self.postMessage(message);
});

self.addEventListener('message', (event: MessageEvent<unknown>) => {
  void handle(event.data);
});
