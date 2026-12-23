import type { Metadata, Viewport } from "next";
import { Atkinson_Hyperlegible_Next } from "next/font/google";
import "./globals.css";
import Header from "@/components/public/Header";
import Footer from "@/components/public/Footer";
import { QueryProvider } from "@/components/QueryProvider";

// Tipografía diseñada para máxima legibilidad (Braille Institute): público amplio, también con baja visión.
const atkinson = Atkinson_Hyperlegible_Next({
  subsets: ["latin"],
  weight: ["400", "500", "700", "800"],
  variable: "--font-atkinson",
  display: "swap",
  // next/font no trae métricas de esta familia: fallback explícito para evitar el aviso
  adjustFontFallback: false,
  fallback: ["system-ui", "Segoe UI", "Arial", "sans-serif"],
});

export const metadata: Metadata = {
  title: {
    default: "Dra. Lina - Especialista en Salud Familiar",
    template: "%s | Dra. Lina",
  },
  description:
    "Dra. Lina María Valencia Arias: médico general, especialista en Salud Familiar y máster en Ecografía Clínica. Consulta médica y ecografías en Rovira, Tolima.",
  openGraph: {
    type: "website",
    locale: "es_CO",
    siteName: "Dra. Lina",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 5,
  themeColor: "#ffffff",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es" className={atkinson.variable}>
      <body className="font-sans">
        <a href="#contenido" className="skip-link">Saltar al contenido</a>
        <QueryProvider>
          <Header />
          <main id="contenido" tabIndex={-1} className="min-h-screen focus:outline-none">
            {children}
          </main>
          <Footer />
        </QueryProvider>
      </body>
    </html>
  );
}
