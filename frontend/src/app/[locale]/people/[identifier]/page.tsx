import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PersonDetailView } from "@/components/person/person-detail-view";
import { getMessages, isLocale } from "@/i18n/config";

type PersonPageProps = {
  params: Promise<{ locale: string; identifier: string }>;
};

export async function generateMetadata({
  params,
}: PersonPageProps): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) {
    return {};
  }
  const messages = getMessages(locale);
  return {
    title: messages.meta.personDetailTitle,
    description: messages.meta.personDetailDescription,
  };
}

export default async function PersonPage({ params }: PersonPageProps) {
  const { locale, identifier } = await params;
  if (!isLocale(locale)) {
    notFound();
  }

  const messages = getMessages(locale);
  return (
    <PersonDetailView
      locale={locale}
      identifier={identifier}
      messages={{ common: messages.common, person: messages.person }}
    />
  );
}
