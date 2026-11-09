import { loadFont as loadInter } from '@remotion/google-fonts/Inter';
import { loadFont as loadOutfit } from '@remotion/google-fonts/Outfit';
import { loadFont as loadMono } from '@remotion/google-fonts/JetBrainsMono';

// The site's three families (index.html loads the same from Google Fonts).
loadInter('normal', { weights: ['400', '500', '600', '700'], subsets: ['latin'] });
loadOutfit('normal', { weights: ['700', '800', '900'], subsets: ['latin'] });
loadMono('normal', { weights: ['400', '500', '600'], subsets: ['latin'] });
