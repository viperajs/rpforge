/** Short labels for links between the public pages (a page's Related links):
 * the landing pages, the guides and the Script Checker. */
import { GUIDE_LINK_LABELS } from './guidePages';
import { HANDLING_PATH } from './handling';
import { LANDING_LINK_LABELS } from './landingPages';
import { CHECKER_PATH } from './scriptChecker';

export const PAGE_LINK_LABELS: Record<string, string> = {
  ...LANDING_LINK_LABELS,
  ...GUIDE_LINK_LABELS,
  [CHECKER_PATH]: 'Free Script Checker',
  [HANDLING_PATH]: 'Handling Tuner',
};
