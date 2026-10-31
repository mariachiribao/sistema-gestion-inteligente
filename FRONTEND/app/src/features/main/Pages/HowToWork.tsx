"use client"

import { Mapa } from "../../consulta/components/Mapa"
import { StepCard } from "../components/StepCard"

export function HowToWork() {

  return (
    <section className=" flex w-full gap-9 h-screen items-center justify-center">
      <section className="w-[46%]">
      {/* Header */}
        <div className="mb-12 text-center">
          <p className="mb-2 text-xs font-medium uppercase tracking-widest text-gray-400">
            Cómo funciona
          </p>
          <h2 className="text-4xl font-bold text-gray-900 md:text-5xl">
            De tu idea a los próximos pasos.
          </h2>
          <p className="mx-auto mt-4 max-w-2xl text-gray-500">
            Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.
          </p>
        </div>

        {/* Cards */}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <StepCard
            number="01"
            label="Tu actividad"
            title="Contá qué querés hacer"
            description="Describí con tus palabras la actividad que querés realizar."
            color="blue"
          />

          <StepCard
            number="02"
            label="El lugar"
            title="Indicá dónde"
            description="Sumá la dirección para relacionar la consulta con información territorial."
            color="teal"
          />

          <StepCard
            number="03"
            label="La orientación"
            title="Explorá cómo seguir"
            description="Revisá pasos, requisitos y fuentes oficiales."
            description2="Podes hacer preguntas de seguimiento."
            color="purple"
          />
        </div>

        {/* Footer text */}
        <p className="mt-10 text-center text-xs text-gray-400">
          Lorem ipsum dolor sit amet, consectetur adipiscing elit. Ut enim ad minim veniam.
        </p>
      </section>
      <section className="w-[50%]">
        <Mapa></Mapa>
      </section>
    </section>
  )
}