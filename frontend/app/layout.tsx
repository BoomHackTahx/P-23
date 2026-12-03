import type { Metadata } from "next";
import Nav from "@/components/Nav";
import { I18nProvider } from "@/lib/i18n";
import "./globals.css";

export const metadata: Metadata = {
  title: "P23 · Recherche sémantique multilingue",
  description: "Moteur de recherche sémantique multilingue",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body>
        <I18nProvider>
          <Nav />
          <main>{children}</main>
        </I18nProvider>
      </body>
    </html>
  );
}
