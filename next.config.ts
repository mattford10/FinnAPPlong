import type { NextConfig } from 'next';
const config: NextConfig = {
  async headers() {
    return [{source: '/:path*', headers: [{key:'X-Content-Type-Options',value:'nosniff'}, {key:'X-Frame-Options',value:'DENY'}, {key:'Referrer-Policy',value:'strict-origin-when-cross-origin'}]}, {source:'/reset',headers:[{key:'Referrer-Policy',value:'no-referrer'}]}];
  },
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${process.env.BACKEND_URL || 'http://127.0.0.1:8002'}/api/:path*` }];
  },
};
export default config;
