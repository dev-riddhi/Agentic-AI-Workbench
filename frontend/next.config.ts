import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async headers() {
    // The public site and demo use full document navigation. Dev needs a hot reload socket.
    if (process.env.NODE_ENV !== "production") return [];
    return ["/", "/demo"].map(source => ({
      source,
      headers: [
        { key: "Content-Security-Policy", value: "connect-src 'none'; form-action 'none'; frame-ancestors 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; img-src 'self' data:; font-src 'self'" },
        { key: "Referrer-Policy", value: "no-referrer" },
      ],
    }));
  },
  allowedDevOrigins: [
    '10.158.122.210',
    'localhost',
    '127.0.0.1',
  ],
};

export default nextConfig;
