/** Whether the first-purchase bonus had slots when this bundle was built
 * (buildLaunchBonus.ts → vite.config.ts `define`): the prerendered /pricing
 * FAQ and the browser's first paint. Pricing then reads GET
 * /credits/launch-bonus itself (src/lib/launchBonus.ts). */
export const BUILD_LAUNCH_BONUS: boolean = __BUILD_LAUNCH_BONUS__;
