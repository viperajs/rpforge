import {Config} from '@remotion/cli/config';

// `npx remotion render Gta6QuietCity out/gta6-quiet-city.mp4` needs no entry
// point on the command line.
Config.setEntryPoint('./src/index.ts');

// Optional footage and voice-over live in assets/ (assets/rec, assets/vo), so
// staticFile('rec/plan-step.mp4') is assets/rec/plan-step.mp4.
Config.setPublicDir('./assets');

Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(95);
Config.setCodec('h264');
Config.setPixelFormat('yuv420p');
// Standard-range BT.709, what the video platforms expect.
Config.setColorSpace('bt709');
Config.setOverwriteOutput(true);

// Optional: a Chrome that is already on this machine (CI, containers).
if (process.env.REMOTION_CHROME_EXECUTABLE) {
  Config.setBrowserExecutable(process.env.REMOTION_CHROME_EXECUTABLE);
}
