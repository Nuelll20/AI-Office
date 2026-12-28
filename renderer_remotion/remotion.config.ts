import { Config } from "@remotion/cli/config";

// Konfigurasi ramah 6GB VRAM: JPEG frame buffer + overwrite otomatis
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
Config.setConcurrency(1);
