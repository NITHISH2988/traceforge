interface Navigator {
  gpu?: {
    requestAdapter(): Promise<unknown>;
  };
}
