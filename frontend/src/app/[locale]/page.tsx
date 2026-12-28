import { notFound } from "next/navigation";

import { HomeExperience } from "@/components/home/home-experience";
import { getMessages, isLocale } from "@/i18n/config";

type LocalePageProps = {
  params: Promise<{ locale: string }>;
};

export default async function LocalePage({ params }: LocalePageProps) {
  const { locale } = await params;
  if (!isLocale(locale)) {
    notFound();
  }

  const messages = getMessages(locale);
  return (
    <HomeExperience
      locale={locale}
      messages={{ common: messages.common, home: messages.home }}
    />
  );
}
