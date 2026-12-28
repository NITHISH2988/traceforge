export function contentSecurityPolicy(options: {
  dev?: boolean;
  proxyOrigin?: string;
} = {}): string {
  const extraConnect = options.proxyOrigin ? ` ${options.proxyOrigin}` : '';
  const connectSrc = options.dev
    ? `connect-src 'self' ws://localhost:* ws://127.0.0.1:* https://huggingface.co https://*.huggingface.co https://hf.co https://*.hf.co https://*.cdn.hf.co${extraConnect}`
    : `connect-src 'self' https://huggingface.co https://*.huggingface.co https://hf.co https://*.hf.co https://*.cdn.hf.co${extraConnect}`;

  return [
    "default-src 'self'",
    "script-src 'self' 'wasm-unsafe-eval'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self'",
    connectSrc,
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; ');
}
