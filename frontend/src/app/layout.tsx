import type { Metadata } from "next";
import { Suspense } from "react";
import { Manrope, Newsreader } from "next/font/google";
import { TooltipProvider } from "@/components/ui/tooltip";
import { HeaderShell, SiteHeader } from "@/components/site-header";
import "./globals.css";

// Interface text: a clean modern sans with tabular figures, so money lines up.
const sans = Manrope({ variable: "--font-ui", subsets: ["latin"] });

// Headlines, verdicts and big amounts: a serif with the gravity of a bank statement.
const display = Newsreader({ variable: "--font-display-face", subsets: ["latin"], axes: ["opsz"] });


export const metadata: Metadata = {
  title: "Countersign: invoice checks",
  description: "Every supplier invoice checked against its purchase order before it is paid.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en-IN" className={`${sans.variable} ${display.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <TooltipProvider delayDuration={200}>
          <Suspense fallback={<HeaderShell active={null} />}>
            <SiteHeader />
          </Suspense>
          <div className="flex flex-1 flex-col">{children}</div>
        </TooltipProvider>
      </body>
    </html>
  );
}
