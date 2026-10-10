import { Consulta } from "../features/consulta/components/Consulta";
import { ConsultaProvider } from "../features/consulta/consulta-provider";

export default function Home() {
  return (
    <div className="flex flex-col flex-1 items-center justify-center bg-zinc-50 font-sans ">
      <main className="flex flex-1 w-full max-w-6xl flex-col items-center justify-between sm:items-start">
        <ConsultaProvider>
          <Consulta />
        </ConsultaProvider>
      </main>
    </div>
  );
}
