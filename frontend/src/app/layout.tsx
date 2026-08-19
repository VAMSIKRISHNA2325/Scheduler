import "@fontsource-variable/ibm-plex-sans";
import type { Metadata } from "next";

import { getPublicConfig } from "@/lib/config/public";

import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Human-Centric Scheduler",
    template: "%s | Human-Centric Scheduler",
  },
  description: "Production scheduling and disruption-recovery decision support.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const { appName } = getPublicConfig();
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main-content">
          Skip to main content
        </a>
        <div data-app-name={appName}>{children}</div>
      </body>
    </html>
  );
}
