/** The RP Forge mark: the anvil fused with a code bracket (promo/logo/, here as
 * public/logo-mark.png). Decorative — the wordmark beside it carries the name. */
export default function BrandMark({ height = 22 }: { height?: number }) {
  return (
    <img
      src="/logo-mark.png"
      alt=""
      width={height * 2}
      height={height}
      decoding="async"
      className="flex-shrink-0"
      style={{ width: height * 2, height }}
    />
  );
}
