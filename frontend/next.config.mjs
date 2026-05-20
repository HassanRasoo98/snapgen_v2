const isDev = process.env.NODE_ENV === "development";

/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(isDev ? {} : { output: "export" }),
  trailingSlash: true,
  images: { unoptimized: true },
  reactStrictMode: true,
  async rewrites() {
    if (!isDev) return [];
    return [
      {
        source: "/api/:path*",
        destination:
          (process.env.NEXT_PUBLIC_DEV_BACKEND ?? "http://localhost:8000") +
          "/api/:path*",
      },
    ];
  },
};

export default nextConfig;
