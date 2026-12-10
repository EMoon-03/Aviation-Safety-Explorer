"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Search" },
  { href: "/trends/", label: "Trends" },
  { href: "/about/", label: "About" },
];

export function SiteHeader() {
  const path = usePathname();
  const current = (href: string) =>
    href === "/" ? path === "/" || path.startsWith("/report") : path.startsWith(href.replace(/\/$/, ""));

  return (
    <header className="site-header">
      <div className="page">
        <Link href="/" className="wordmark">
          Aviation Safety Explorer
        </Link>
        <nav className="site-nav" aria-label="Main">
          {LINKS.map((l) => (
            <Link key={l.href} href={l.href} aria-current={current(l.href) ? "page" : undefined}>
              {l.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
