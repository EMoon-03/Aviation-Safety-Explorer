/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static HTML export: FastAPI serves web/out, so the whole site is one container.
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default nextConfig;
