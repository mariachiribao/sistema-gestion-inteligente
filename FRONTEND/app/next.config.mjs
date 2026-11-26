/** @type {import('next').NextConfig} */
const nextConfig = {
  devIndicators: false,
  experimental: {
    serverActions: {
      // Carga de documentos del kit en la simulación: el archivo viaja en base64 (máx. 4 MB → ~5,4 MB).
      // El valor por defecto de Next es 1 MB.
      bodySizeLimit: "6mb",
    },
  },
};

export default nextConfig;
