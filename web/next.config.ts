import type { NextConfig } from "next";

// Static files only: Python serves them, and Node is never needed to run the app.
const config: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  reactStrictMode: true,
};

export default config;
