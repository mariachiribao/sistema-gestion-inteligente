// components/StepCard.tsx
interface StepCardProps {
  number: string
  label: string
  title: string
  description: string
  description2?: string
  color?: "teal" | "blue" | "purple"
}

// components/StepCard.tsx
export function StepCard({
  number,
  label,
  title,
  description,
  description2,
  color = "teal"
}: StepCardProps) {
  const styles = {
    teal: {
      badge: "bg-[#e6f7f5] text-[#0d9488]",
      circleBg: "bg-[#d1faf3]",
      circleDot: "bg-[#5eead4]",
      label: "text-[#0d9488]",
    },
    blue: {
      badge: "bg-blue-50 text-blue-600",
      circleBg: "bg-blue-100",
      circleDot: "bg-blue-400",
      label: "text-blue-600",
    },
    purple: {
      badge: "bg-purple-50 text-purple-600",
      circleBg: "bg-purple-100",
      circleDot: "bg-purple-400",
      label: "text-purple-600",
    },
  }

  const s = styles[color]

  return (
    <div className="w-[100%] flex h-full flex-col rounded-lg bg-white p-6 shadow-[0_2px_12px_rgba(0,0,0,0.06)]">
      {/* Badge + círculo (altura fija) */}
      <div className="mb-5 flex h-10 items-center justify-between">
        <span className={`rounded-md px-2.5 py-1 text-xs font-medium ${s.badge}`}>
          {number}
        </span>

        <div className={`relative h-8 w-8 rounded-full ${s.circleBg}`}>
          <div className={`absolute -right-0.5 top-1/2 h-3 w-3 -translate-y-1/2 rounded-full ${s.circleDot}`} />
        </div>
      </div>

      {/* Contenido (crece para empujar la línea abajo) */}
      <div className="flex flex-1 flex-col">
        <p className={`mb-1.5 text-[11px] font-medium uppercase tracking-wider ${s.label}`}>
          {label}
        </p>
        <h3 className="mb-2 text-[17px] font-semibold leading-tight text-gray-900">
          {title}
        </h3>
        <p className="text-sm leading-relaxed text-gray-500">{description}</p>

        {description2 && (
          <p className="mt-1 text-sm leading-relaxed text-gray-500">{description2}</p>
        )}
      </div>

      {/* Línea inferior (siempre abajo) */}
      <div className="mt-5 border-t border-gray-100" />
    </div>
  )
}