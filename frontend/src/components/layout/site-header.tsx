"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Clapperboard, Languages } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  getAlternateLocale,
  getDirection,
  type Locale,
  type Messages,
} from "@/i18n/config";
import { localeSwitchPath, searchPath, statusPath } from "@/lib/routes";
import { cn } from "@/lib/utils";

type SiteHeaderProps = {
  locale: Locale;
  messages: Messages;
};

type NavItem = {
  key: string;
  href: string;
  label: string;
  active: boolean;
};

function LocaleSwitchLink({
  locale,
  messages,
}: {
  locale: Locale;
  messages: Pick<Messages, "localeSwitchLabel" | "nav">;
}) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const alternate = getAlternateLocale(locale);
  const basePath = localeSwitchPath(pathname, alternate);
  const query = searchParams.toString();
  const href = query ? `${basePath}?${query}` : basePath;

  return (
    <Button
      asChild
      variant="ghost"
      size="sm"
      className="border border-white/10 bg-white/[0.03] text-foreground hover:bg-white/[0.07]"
    >
      <Link
        href={href}
        hrefLang={alternate}
        lang={alternate}
        dir={getDirection(alternate)}
        aria-label={messages.nav.localeSwitchAria}
      >
        <Languages aria-hidden="true" className="size-4" />
        {messages.localeSwitchLabel}
      </Link>
    </Button>
  );
}

function LocaleSwitchFallback({
  locale,
  messages,
}: {
  locale: Locale;
  messages: Pick<Messages, "localeSwitchLabel" | "nav">;
}) {
  const alternate = getAlternateLocale(locale);

  return (
    <Button
      asChild
      variant="ghost"
      size="sm"
      className="border border-white/10 bg-white/[0.03] text-foreground hover:bg-white/[0.07]"
    >
      <Link
        href={`/${alternate}`}
        hrefLang={alternate}
        lang={alternate}
        dir={getDirection(alternate)}
        aria-label={messages.nav.localeSwitchAria}
      >
        <Languages aria-hidden="true" className="size-4" />
        {messages.localeSwitchLabel}
      </Link>
    </Button>
  );
}

function navLinkClass(active: boolean, compact: boolean) {
  return cn(
    "inline-flex shrink-0 items-center rounded-full border font-medium whitespace-nowrap transition-colors focus-visible:ring-2 focus-visible:ring-ring/60",
    compact ? "px-3 py-1.5 text-xs" : "px-3.5 py-2 text-sm",
    active
      ? "border-primary/25 bg-primary/10 text-primary"
      : "border-transparent text-muted-foreground hover:bg-white/[0.05] hover:text-foreground",
  );
}

export function SiteHeader({ locale, messages }: SiteHeaderProps) {
  const pathname = usePathname();
  const homeHref = `/${locale}`;
  const searchHref = `/${locale}/search`;
  const isHome = pathname === homeHref;
  const isSearch = pathname === searchHref;
  const isDetail =
    pathname.startsWith(`/${locale}/titles/`) || pathname.startsWith(`/${locale}/people/`);
  const isStatus = pathname === statusPath(locale);

  const items: NavItem[] = [
    { key: "home", href: homeHref, label: messages.nav.home, active: isHome },
    {
      key: "search",
      href: searchHref,
      label: messages.nav.search,
      active: isSearch || isDetail,
    },
    {
      key: "movies",
      href: searchPath(locale, { kind: "movie" }),
      label: messages.nav.movies,
      active: false,
    },
    {
      key: "tv",
      href: searchPath(locale, { kind: "tv_show" }),
      label: messages.nav.tvShows,
      active: false,
    },
    { key: "status", href: statusPath(locale), label: messages.nav.status, active: isStatus },
  ];

  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.07] bg-background/80 backdrop-blur-xl">
      <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3 sm:px-6 lg:px-8">
        <Link
          href={homeHref}
          className="flex items-center gap-2.5 rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
        >
          <span
            aria-hidden="true"
            className="flex size-9 items-center justify-center rounded-xl border border-primary/25 bg-primary/10 text-primary"
          >
            <Clapperboard className="size-4.5" />
          </span>
          <span className="flex flex-col leading-tight">
            <span className="text-sm font-semibold tracking-[0.16em] text-foreground uppercase">
              {messages.brand.name}
            </span>
            <span className="hidden text-[11px] text-muted-foreground sm:block">
              {messages.brand.tagline}
            </span>
          </span>
        </Link>

        <nav
          aria-label={messages.nav.primary}
          className="mx-auto hidden items-center gap-1 md:flex"
        >
          {items.map((item) => (
            <Link
              key={item.key}
              href={item.href}
              aria-current={item.active ? "page" : undefined}
              className={navLinkClass(item.active, false)}
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="ms-auto flex items-center gap-2 md:ms-0">
          <Suspense fallback={<LocaleSwitchFallback locale={locale} messages={messages} />}>
            <LocaleSwitchLink locale={locale} messages={messages} />
          </Suspense>
        </div>

        <nav
          aria-label={messages.nav.primary}
          className="scrollbar-subtle order-last flex w-full items-center gap-1 overflow-x-auto pb-0.5 md:hidden"
        >
          {items.map((item) => (
            <Link
              key={item.key}
              href={item.href}
              aria-current={item.active ? "page" : undefined}
              className={navLinkClass(item.active, true)}
            >
              {item.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
