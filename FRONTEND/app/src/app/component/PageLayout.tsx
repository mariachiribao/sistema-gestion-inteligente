'use client';

import { useConsulta } from "../../features/consulta/use-consulta";
import { Main } from "../../features/main/Main";
import QueryStartedLayout from "../../features/queryStarted/QueryStartedLayout";
import { QuerySelector } from "./QuerySelector";

export default function PageLayout() {
    const { consultaIniciada } = useConsulta();

    return (
        <div className="flex flex-col flex-1 min-h-dvh w-full max-w-full overflow-x-hidden items-center justify-start sm:justify-center bg-zinc-50 font-sans">
            <div className="w-full max-w-full">
                <QuerySelector />
            </div>

            {consultaIniciada ? (
                <main className="w-full max-w-full flex-1">
                    <QueryStartedLayout />
                </main>
            ) : (
                <main className="w-full max-w-full flex-1">
                    <Main />
                </main>
            )}
        </div>
    );
}