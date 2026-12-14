// Two ways this site is built:
// - On Vercel (VERCEL=1): a normal Next.js build. Next forwards /api/* to the
//   Cloud Run API, so the site and API share one address.
// - Everywhere else (Docker, CI): a static export in web/out that FastAPI serves
//   next to the API in one container.
const apiOrigin =
  process.env.AVSAFE_API_ORIGIN ?? "https://aviation-safety-explorer-769545290261.us-east1.run.app";

/** @type {import('next').NextConfig} */
const nextConfig = {
  trailingSlash: true,
  images: { unoptimized: true },
  ...(process.env.VERCEL
    ? {
        async rewrites() {
          return [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }];
        },
      }
    : { output: "export" }),
};

export default nextConfig;
