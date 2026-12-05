import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Revora AI — Hotel Revenue Intelligence",
  description:
    "Predict demand. Optimize pricing. Maximize revenue. Revora AI brings forecasting, cancellation intelligence, and explainable pricing recommendations into one revenue workspace.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-950 font-sans text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
