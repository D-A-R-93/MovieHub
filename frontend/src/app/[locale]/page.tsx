import Link from "next/link";
import { ArrowUpRight, Clapperboard, Languages } from "lucide-react";

import { ReadinessPanel } from "@/components/readiness-panel";
import { Button } from "@/components/ui/button";
import {
  getAlternateLocale,
  getDirection,
  getMessages,
  isLocale,
} from "@/i18n/config";
import { notFound } from "next/navigation";

type LocalePageProps = {
  params: Promise<{ locale: string }>;
};

export default async function LocalePage({ params }: LocalePageProps) {
  const { locale } = await params;
  if (!isLocale(locale)) {
    notFound();
  }

  const messages = getMessages(locale);
  const alternateLocale = getAlternateLocale(locale);

  return (
    <div className="relative isolate min-h-dvh overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-20 bg-[radial-gradient(ellipse_80%_55%_at_50%_-10%,rgba(232,190,102,0.16),transparent_65%),radial-gradient(ellipse_50%_40%_at_100%_100%,rgba(76,96,168,0.16),transparent_70%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-10 opacity-[0.035] [background-image:linear-gradient(to_right,white_1px,transparent_1px),linear-gradient(to_bottom,white_1px,transparent_1px)] [background-size:56px_56px]"
      />

      <div className="mx-auto flex min-h-dvh w-full max-w-6xl flex-col px-5 py-6 sm:px-8 sm:py-8">
        <header className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden="true"
              className="flex size-9 items-center justify-center rounded-xl border border-primary/25 bg-primary/10 text-primary"
            >
              <Clapperboard className="size-4.5" />
            </span>
            <span className="text-sm font-semibold tracking-[0.18em] text-foreground/90 uppercase">
              MovieHub
            </span>
          </div>

          <Button
            asChild
            variant="ghost"
            size="sm"
            className="border border-white/10 bg-white/[0.03] text-foreground hover:bg-white/[0.07]"
          >
            <Link
              href={`/${alternateLocale}`}
              hrefLang={alternateLocale}
              lang={alternateLocale}
              dir={getDirection(alternateLocale)}
            >
              <Languages aria-hidden="true" className="size-4" />
              {messages.localeSwitchLabel}
            </Link>
          </Button>
        </header>

        <main className="flex flex-1 flex-col justify-center py-12 sm:py-16">
          <div className="grid items-center gap-10 lg:grid-cols-[1.08fr_0.92fr] lg:gap-14">
            <section aria-labelledby="page-heading" className="max-w-2xl">
              <p className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/[0.07] px-3 py-1 text-xs font-medium tracking-wide text-primary">
                <span aria-hidden="true" className="size-1.5 rounded-full bg-primary" />
                {messages.eyebrow}
              </p>
              <h1
                id="page-heading"
                className="mt-5 text-balance text-4xl leading-[1.18] font-semibold tracking-tight text-foreground sm:text-5xl lg:text-[3.4rem]"
              >
                {messages.heading}
              </h1>
              <p className="mt-5 max-w-xl text-pretty text-base leading-8 text-muted-foreground sm:text-lg">
                {messages.intro}
              </p>
            </section>

            <ReadinessPanel labels={messages.status} components={messages.components} />
          </div>

          <section aria-labelledby="foundation-heading" className="mt-12 sm:mt-16">
            <h2
              id="foundation-heading"
              className="text-xs font-semibold tracking-[0.16em] text-muted-foreground uppercase"
            >
              {messages.foundation.title}
            </h2>
            <ul className="mt-4 grid gap-3 sm:grid-cols-3">
              {messages.foundation.items.map((item, index) => (
                <li
                  key={item.title}
                  className="group rounded-2xl border border-white/[0.07] bg-white/[0.025] p-4 transition-colors hover:border-white/15 hover:bg-white/[0.045]"
                >
                  <div className="flex items-center justify-between gap-3">
                    <h3 className="text-sm font-semibold text-foreground">{item.title}</h3>
                    <span
                      aria-hidden="true"
                      className="text-xs font-medium text-muted-foreground/70"
                    >
                      {String(index + 1).padStart(2, "0")}
                    </span>
                  </div>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    {item.description}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        </main>

        <footer className="flex flex-col gap-2 border-t border-white/[0.07] pt-5 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
          <p>{messages.footer}</p>
          <p className="inline-flex items-center gap-1.5">
            <ArrowUpRight aria-hidden="true" className="size-3.5" />
            <span>FastAPI · PostgreSQL · Redis · Next.js</span>
          </p>
        </footer>
      </div>
    </div>
  );
}
