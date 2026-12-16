"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/analyse", label: "Analyze" },
  { href: "/docs", label: "Docs" },
];

export function Logo({ dark = false }: { dark?: boolean }) {
  return (
    <Link href="/" className={cn("flex items-center gap-2.5 text-[19px] font-semibold tracking-tight", dark && "text-white")}>
      <ShieldCheck className="size-8 text-primary" strokeWidth={2.2} />
      SafeFirst
    </Link>
  );
}

export function SiteNav() {
  const path = usePathname();
  const active = (h: string) => (h === "/" ? path === "/" : path.startsWith(h));
  return (
    <header className="sticky top-0 z-50 border-b bg-background/85 backdrop-blur-md">
      <div className="wrap flex h-[72px] items-center justify-between gap-6">
        <div className="flex items-center gap-10">
          <Logo />
          <nav className="hidden items-center gap-7 sm:flex" aria-label="Main">
            {LINKS.map((l) => (
              <Link key={l.href} href={l.href} aria-current={active(l.href) ? "page" : undefined}
                className={cn("relative py-1 text-[15px] font-medium text-foreground/70 transition-colors hover:text-foreground",
                  active(l.href) && "text-foreground after:absolute after:inset-x-0 after:-bottom-[3px] after:h-0.5 after:bg-foreground")}>
                {l.label}
              </Link>
            ))}
          </nav>
        </div>
        <Link href="/analyse" className={buttonVariants()}>Analyze footage</Link>
      </div>
      <nav className="wrap flex gap-6 pb-3 sm:hidden" aria-label="Main (mobile)">
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href} className={cn("text-sm font-medium text-foreground/60", active(l.href) && "text-foreground underline underline-offset-8")}>{l.label}</Link>
        ))}
      </nav>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="border-t">
      <div className="wrap flex flex-col gap-3 py-8 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
        <p>© 2026 SafeFirst · PCVK Final Project, ITS · Group 6</p>
      </div>
    </footer>
  );
}
