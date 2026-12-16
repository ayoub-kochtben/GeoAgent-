// Proxy de développement : /api -> backend FastAPI (API_URL, par défaut http://localhost:8002).
module.exports = {
  '/api': { target: process.env.API_URL || 'http://localhost:8002', secure: false, changeOrigin: true },
};
