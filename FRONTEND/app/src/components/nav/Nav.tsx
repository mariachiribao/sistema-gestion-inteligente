import { TadiaLogo } from "../logo/TadiaLogo"

export default function Nav() {
  return (
    <nav className="border-b border-nav w-[80%]">
      <div className="flex h-14 w-full content-center justify-between">
        <div className="flex items-center h-full">
          <TadiaLogo variant="dark" className="h-9 sm:h-10 w-auto" />
        </div>

        <div className="flex items-center">
          <a
            href="#recorrido-tramite"
            className="text-xs sm:text-sm font-bold text-[#035C80] hover:underline"
          >
            Cómo funciona
          </a>
        </div>
      </div>
    </nav>
  )
}
