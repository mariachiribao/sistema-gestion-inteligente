"use client"
type TramiteCardProps = {
  titulo?: string
  valor: string
}

export default function CardResume({titulo, valor}: TramiteCardProps) {

  return (
    <div className="rounded-xl bg-[#EDF4FF] w-[20rem] h-[8rem] content-start p-5 flex flex-col">
      <p className="text-xs font-medium uppercase tracking-wide text-[#035C80]">
        {titulo}
      </p>
      <p className="mt-1 text-lg font-semibold text-zinc-900">
        {valor}
      </p>
    </div>
  )
}
