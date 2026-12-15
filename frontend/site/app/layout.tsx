import { Geist, Geist_Mono } from "next/font/google";
import "./site.css";

const sans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const mono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });
const root = new URL(process.env.DESKLOOM_STATIC_SITE!).pathname;
const policy = "connect-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'; img-src 'self' data:; font-src 'self'; media-src 'self'";

export const metadata = {
  referrer: "no-referrer",
  icons: { icon: root + "icon.svg", apple: root + "apple-icon.png" },
};

export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en" className={`${sans.variable} ${mono.variable}`}>
    <head>
      <meta httpEquiv="Content-Security-Policy" content={policy}/>
    </head>
    <body className="antialiased">{children}</body>
  </html>;
}
