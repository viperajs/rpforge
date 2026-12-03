// The CLI's and studio's settings; the bundler part is shared with
// scripts/render.mjs through webpack.cjs.
import { Config } from '@remotion/cli/config';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const { webpackOverride, browserExecutable } = require('./webpack.cjs');

Config.setBrowserExecutable(browserExecutable);
Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(95);
Config.setConcurrency(Number(process.env.REMOTION_CONCURRENCY ?? 4));
Config.overrideWebpackConfig(webpackOverride);
