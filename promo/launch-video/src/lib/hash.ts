/** Deterministic hash → [0, 1). Same input, same frame, every render. */
export const hash = (n: number) => {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};
