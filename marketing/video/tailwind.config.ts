// The site's Tailwind theme, unchanged; only the files to scan are this video's.
import site from '../../frontend-react/tailwind.config';

export default { ...site, content: ['./src/**/*.{ts,tsx}', '../../frontend-react/src/components/Icon.tsx', '../../frontend-react/src/components/chat/DiffView.tsx', '../../frontend-react/src/components/home/code.tsx'] };
