'use client';

import { ConsultaProvider } from "../features/consulta/consulta-provider";
import { SimulacionProvider } from "../features/simulacion/simulacion-provider";


export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ConsultaProvider>
      <SimulacionProvider>
        {children}
      </SimulacionProvider>
    </ConsultaProvider>
  );
}