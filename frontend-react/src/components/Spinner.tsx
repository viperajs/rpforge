export default function Spinner({ size = 40 }: { size?: number }) {
  return (
    <span
      className="spinner"
      style={{
        width: size,
        height: size,
        borderWidth: Math.max(2, Math.round(size / 16)),
      }}
    />
  );
}
