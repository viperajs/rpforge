import { Config } from '@remotion/cli/config';

// H.264, 30 fps (the compositions say 30), yuv420p so every phone and editor plays it.
Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(95);
Config.setCodec('h264');
Config.setCrf(16);
Config.setPixelFormat('yuv420p');
Config.setOverwriteOutput(true);
// Optional: a Chrome Headless Shell already on the machine (else Remotion downloads one).
if (process.env.REMOTION_BROWSER) Config.setBrowserExecutable(process.env.REMOTION_BROWSER);
