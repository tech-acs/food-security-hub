import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Self-contained server bundle for the Docker image (.next/standalone).
  output: "standalone",
  // Optional separate build folder, so a verification build never overwrites a running server's .next.
  distDir: process.env.NEXT_DIST_DIR || ".next",
  typescript: { tsconfigPath: process.env.NEXT_TSCONFIG || "tsconfig.json" },
  poweredByHeader: false,
  // The commit this frontend was built from (Vercel sets VERCEL_GIT_COMMIT_SHA), for the System Monitor and
  // frontend error reports.
  env: { NEXT_PUBLIC_COMMIT_SHA: process.env.VERCEL_GIT_COMMIT_SHA ?? process.env.NEXT_PUBLIC_COMMIT_SHA ?? "" },
  reactStrictMode: true,
};

export default nextConfig;
