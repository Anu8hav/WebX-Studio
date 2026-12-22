import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  experimental: { turbopackPluginRuntimeStrategy: "workerThreads" },
  async rewrites() {
    return [{ source: "/api/workspace/:path*", destination: (process.env.WORKSPACE_PROXY_URL || "http://127.0.0.1:18000") + "/:path*" }];
  },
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
