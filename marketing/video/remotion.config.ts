// Settings for `remotion studio` and the CLI. The final render goes through
// scripts/render.mjs, which sets the same things explicitly.
import { Config } from '@remotion/cli/config';

Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(96);
Config.setPixelFormat('yuv420p');
Config.setCodec('h264');
Config.setCrf(16);
Config.setOverwriteOutput(true);
