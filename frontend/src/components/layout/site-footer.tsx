import Link from "next/link";
import { Clapperboard } from "lucide-react";

import type { Locale, Messages } from "@/i18n/config";
import { searchPath, statusPath } from "@/lib/routes";

type SiteFooterProps = {
  locale: Locale;
  messages: Messages;
};

export function SiteFooter({ locale, messages }: SiteFooterProps) {
  const links = [
    { href: `/${locale}`, label: messages.nav.home },
    { href: `/${locale}/search`, label: messages.nav.search },
    { href: searchPath(locale, { kind: "movie" }), label: messages.nav.movies },
    { href: searchPath(locale, { kind: "tv_show" }), label: messages.nav.tvShows },
    { href: statusPath(locale), label: messages.nav.status },
  ];

  return (
    <footer className="mt-16 border-t border-white/[0.07] bg-black/20">
      <div className="mx-auto grid w-full max-w-7xl gap-8 px-4 py-10 sm:px-6 lg:grid-cols-[1.1fr_0.7fr_1.1fr] lg:px-8">
        <div className="space-y-3">
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden="true"
              className="flex size-8 items-center justify-center rounded-lg border border-primary/25 bg-primary/10 text-primary"
            >
              <Clapperboard className="size-4" />
            </span>
            <span className="text-sm font-semibold tracking-[0.16em] text-foreground uppercase">
              {messages.brand.name}
            </span>
          </div>
          <p className="max-w-sm text-sm leading-6 text-muted-foreground">{messages.footer.tagline}</p>
          <p className="max-w-sm text-xs leading-6 text-muted-foreground/80">{messages.footer.rights}</p>
        </div>

        <nav aria-label={messages.footer.nav}>
          <h2 className="text-xs font-semibold tracking-[0.14em] text-muted-foreground uppercase">
            {messages.footer.nav}
          </h2>
          <ul className="mt-3 space-y-2">
            {links.map((link) => (
              <li key={link.href}>
                <Link
                  href={link.href}
                  className="rounded-sm text-sm text-foreground/80 outline-none transition-colors hover:text-primary focus-visible:ring-2 focus-visible:ring-ring/60"
                >
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="space-y-3 text-xs leading-6 text-muted-foreground">
          <p
            lang="en"
            dir="ltr"
            className="rounded-xl border border-white/10 bg-white/[0.03] px-3 py-2.5 text-start text-sm font-medium text-foreground/85"
          >
            {messages.footer.attribution}
          </p>
          <p>{messages.footer.attributionNote}</p>
        </div>
      </div>
    </footer>
  );
}
