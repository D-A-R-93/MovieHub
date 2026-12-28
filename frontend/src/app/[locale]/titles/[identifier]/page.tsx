import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { TitleDetailView } from "@/components/title/title-detail-view";
import { getMessages, isLocale } from "@/i18n/config";

type TitlePageProps = {
  params: Promise<{ locale: string; identifier: string }>;
};

export async function generateMetadata({
  params,
}: TitlePageProps): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) {
    return {};
  }
  const messages = getMessages(locale);
  return {
    title: messages.meta.titleDetailTitle,
    description: messages.meta.titleDetailDescription,
  };
}

export default async function TitlePage({ params }: TitlePageProps) {
  const { locale, identifier } = await params;
  if (!isLocale(locale)) {
    notFound();
  }

  const messages = getMessages(locale);
  return (
    <TitleDetailView
      locale={locale}
      identifier={identifier}
      messages={{ common: messages.common, title: messages.title }}
    />
  );
}
