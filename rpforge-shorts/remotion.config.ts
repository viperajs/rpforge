// Render settings shared by `remotion studio` and `remotion render`.
// https://www.remotion.dev/docs/config
import {Config} from '@remotion/cli/config';

Config.setVideoImageFormat('jpeg');
// Flat dark backgrounds band and smear under default JPEG quality (80); text
// edges stay crisp at 95.
Config.setJpegQuality(95);
Config.setCodec('h264');
// Platforms re-encode every upload, so give them a clean master.
Config.setCrf(16);
Config.setPixelFormat('yuv420p');
// Standard HD color: BT.709, limited range. Remotion's current default leaves
// the H.264 stream full-range (yuvj420p) and untagged, which some players and
// platform transcoders read with lifted or crushed blacks.
Config.setColorSpace('bt709');
Config.setOverwriteOutput(true);
