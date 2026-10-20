import { Config } from "@remotion/cli/config";

// Logo, voice, music and gameplay clips are all served from assets/.
Config.setPublicDir("assets");
Config.setVideoImageFormat("jpeg");
Config.setJpegQuality(95);
Config.setOverwriteOutput(true);
