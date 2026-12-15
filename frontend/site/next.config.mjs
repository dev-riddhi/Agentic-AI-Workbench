import { resolve } from "node:path";
import { basePath, site } from "./config.mjs";

const config = {
  output: "export",
  trailingSlash: true,
  basePath,
  turbopack: { root: resolve(import.meta.dirname, "..") },
  images: { unoptimized: true },
  env: { DESKLOOM_STATIC_SITE: site },
  devIndicators: false,
};

export default config;
