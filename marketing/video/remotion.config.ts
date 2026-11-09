import { Config } from '@remotion/cli/config';

Config.setVideoImageFormat('jpeg');
Config.setOverwriteOutput(true);
Config.setPublicDir('public');
if (process.env.CHROME_PATH) Config.setBrowserExecutable(process.env.CHROME_PATH);
