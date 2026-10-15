import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import Nav from "../components/nav/Nav";
import { ConsultaProvider } from "../features/consulta/consulta-provider";
import { Providers } from "./providers";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata = {
  title: "ARGENTINA EMPRENDE",
  description: "Busuqueda de requisitos y ubicacion para negocios en toda argentina",
  icons: {
    icon: '/logo2.svg',
  },
};

export default function RootLayout({ children }) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <Providers>
          <header>
            <Nav></Nav>
          </header>
          <main>
            {children}
          </main>
        </Providers>
      </body>
    </html>
  );
}
