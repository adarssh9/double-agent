import type { NextConfig } from "next";

// A fully static site: every game is a JSON replay, so it can be hosted anywhere for free.
// (Cache Components and Partial Prefetching are not supported with static exports.)
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
