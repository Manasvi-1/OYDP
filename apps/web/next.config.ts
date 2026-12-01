import type { NextConfig } from 'next'

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  experimental: {
    serverActions: {
      bodySizeLimit: '2mb',
    },
  },
  async headers() {
    return [{
      source: '/:path*',
      headers: [
        { key: 'X-Content-Type-Options', value: 'nosniff' },
        { key: 'Referrer-Policy', value: 'no-referrer' },
        { key: 'X-Frame-Options', value: 'DENY' },
        { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=()' },
      ],
    }]
  },
  async rewrites() {
    return [
      { source: '/favicon.ico', destination: '/icon.svg' },
      // Standalone concept showcase (public/showcase/index.html).
      { source: '/showcase', destination: '/showcase/index.html' },
      { source: '/showcase/', destination: '/showcase/index.html' },
    ]
  },
}

export default nextConfig
