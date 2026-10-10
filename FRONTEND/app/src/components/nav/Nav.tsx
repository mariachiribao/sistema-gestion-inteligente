export default function Nav() {
    return (
        <nav className="flex h-14 items-center place-content-around gap-8 border-b-1 border-nav">
            <div>
                <img className="h-12 w-auto" src="/Logo.webp" alt="Logo Ciudad de Buenos aires" />
            </div>

            <div>
                <a href="#" className="text-xs font-bold text-link ">Comó funciona</a>
            </div>
        </nav>
    );
}
