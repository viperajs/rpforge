import {Config} from '@remotion/cli/config';

// The container ships Playwright's headless shell; reuse it instead of letting
// Remotion download its own. Override with REMOTION_BROWSER on another machine.
const browser = process.env.REMOTION_BROWSER
  ?? '/opt/pw-browsers/chromium_headless_shell-1194/chrome-linux/headless_shell';
Config.setBrowserExecutable(browser);
Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(95);
Config.setCodec('h264');
Config.setPixelFormat('yuv420p');
Config.setColorSpace('bt709');
Config.setAudioCodec('aac');
Config.setAudioBitrate('192k');
