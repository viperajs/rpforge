/** RP Forge's own profiles: the footer's icons (components/Footer.tsx) and the
 * Organization's sameAs in the JSON-LD (lib/structuredData.ts). */
export const SOCIAL_PROFILES = [
  { label: 'TikTok', href: 'https://www.tiktok.com/@rp.forge.ai' },
  { label: 'X', href: 'https://x.com/rpforge1' },
  { label: 'Instagram', href: 'https://www.instagram.com/rpforge_ai' },
  { label: 'YouTube', href: 'https://www.youtube.com/@rpforgeai' },
  { label: 'Discord', href: 'https://discord.gg/rfcWARKgpc' },
] as const;

export type SocialLabel = (typeof SOCIAL_PROFILES)[number]['label'];
