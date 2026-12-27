import vitals from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
  ...vitals,
  ...typescript,
  { ignores: ["out/", ".next/", "node_modules/", "next-env.d.ts", "src/lib/api-types.ts"] },
  { rules: { "@next/next/no-img-element": "off" } }, // no image server: Python sends pictures at the right size
];

export default config;
