import type { Metadata } from "next";
import "@fontsource/barlow-semi-condensed/400.css";
import "@fontsource/barlow-semi-condensed/500.css";
import "@fontsource/barlow-semi-condensed/600.css";
import "@fontsource/barlow-semi-condensed/700.css";
import "@fontsource-variable/source-serif-4";
import "./globals.css";
import { SiteHeader } from "@/components/SiteHeader";
import { DemoBanner } from "@/components/DemoBanner";

export const metadata: Metadata = {
  title: "Aviation Safety Explorer",
  description:
    "Search NTSB accident reports and NASA ASRS incident reports, see what caused them, and find which causes are rising.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <DemoBanner />
        <SiteHeader />
        <main className="page">{children}</main>
        <footer className="site-footer">
          <div className="page">
            <p>
              Built from public NTSB and NASA ASRS data. This is an independent project, not an official
              NTSB, NASA or FAA product. Predicted causes come from a machine-learning model and can be wrong.
              For official findings, see the NTSB docket.
            </p>
            <p>
              Source code on <a href="https://github.com/EMoon-03/Aviation-Safety-Explorer">GitHub</a>.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
