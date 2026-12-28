import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { notFound } from "next/navigation";

import { ReadinessPanel } from "@/components/readiness-panel";
import { Button } from "@/components/ui/button";
import { getMessages, isLocale } from "@/i18n/config";

type StatusPageProps = {
  params: Promise<{ locale: string }>;
};

export async function generateMetadata({
  params,
}: StatusPageProps): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) {
    return {};
  }
  const messages = getMessages(locale);
  return {
    title: messages.meta.statusTitle,
    description: messages.meta.statusDescription,
  };
}

export default async function StatusPage({ params }: StatusPageProps) {
  const { locale } = await params;
  if (!isLocale(locale)) {
    notFound();
  }

  const messages = getMessages(locale);

  return (
    <div className="mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14 lg:px-8">
      <header className="max-w-2xl">
        <p className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/[0.07] px-3 py-1 text-xs font-medium tracking-wide text-primary">
          <span aria-hidden="true" className="size-1.5 rounded-full bg-primary" />
          {messages.statusPage.eyebrow}
        </p>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
          {messages.statusPage.heading}
        </h1>
        <p className="mt-3 text-pretty text-sm leading-7 text-muted-foreground sm:text-base">
          {messages.statusPage.intro}
        </p>
      </header>

      <div className="mt-8">
        <ReadinessPanel labels={messages.status} components={messages.components} />
      </div>

      <div className="mt-6">
        <Button asChild variant="outline">
          <Link href={`/${locale}`}>
            <ArrowLeft aria-hidden="true" className="size-4 rtl:rotate-180" />
            {messages.common.backHome}
          </Link>
        </Button>
      </div>
    </div>
  );
}
