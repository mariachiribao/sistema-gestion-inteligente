'use client';

import { Consulta } from "../../features/consulta/components/Consulta";
import { useConsulta } from "../../features/consulta/use-consulta";
import { MainStarted } from "../../components/mainStarted/MainStarted";



export default function PageLayout() {
    const { consultaIniciada } = useConsulta();

    return (
        <div className="flex flex-col flex-1 items-center justify-center bg-zinc-50 font-sans">

            {consultaIniciada ? ( 
                <main className="w-full">
                    <MainStarted /> 
                </main>
            ):(
                <main className="flex flex-1 w-full max-w-6xl flex-col items-center justify-between sm:items-start">
                    <Consulta />
                </main>
            )}   
                
        </div >
    );
}