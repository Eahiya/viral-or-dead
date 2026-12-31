import type { NextConfig } from "next";

// Every page but the start page needs the API, which the online demo does not have.
const APP_PAGES = ["/a/:path*", "/login", "/reels", "/scoreboard", "/status"];

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  redirects: async () =>
    process.env.NEXT_PUBLIC_DEMO_ONLY === "1"
      ? APP_PAGES.map((source) => ({ source, destination: "/", permanent: false }))
      : [],
};

export default config;
