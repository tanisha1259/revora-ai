import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Revora AI - Hotel Revenue Intelligence",
    template: "%s · Revora AI",
  },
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
      <body className="min-h-screen bg-canvas font-sans text-ink antialiased">
        {children}
      </body>
    </html>
  );
}
