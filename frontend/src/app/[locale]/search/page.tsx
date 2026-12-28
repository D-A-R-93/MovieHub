import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { SearchExperience } from "@/components/search/search-experience";
import { Skeleton } from "@/components/ui/skeleton";
import { getMessages, isLocale } from "@/i18n/config";

type SearchPageProps = {
  params: Promise<{ locale: string }>;
};

export async function generateMetadata({
  params,
}: SearchPageProps): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) {
    return {};
  }
  const messages = getMessages(locale);
  return {
    title: messages.meta.searchTitle,
    description: messages.meta.searchDescription,
  };
}

function SearchFallback({ label }: { label: string }) {
  return (
    <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 sm:py-12 lg:px-8">
      <span role="status" className="sr-only">
        {label}
      </span>
      <div aria-hidden="true" className="space-y-4">
        <Skeleton className="h-6 w-24 rounded-full" />
        <Skeleton className="h-10 w-72 max-w-full" />
        <Skeleton className="h-4 w-full max-w-xl" />
        <Skeleton className="mt-8 h-64 w-full rounded-3xl" />
        <Skeleton className="mt-10 h-72 w-full rounded-2xl" />
      </div>
    </div>
  );
}

export default async function SearchPage({ params }: SearchPageProps) {
  const { locale } = await params;
  if (!isLocale(locale)) {
    notFound();
  }

  const messages = getMessages(locale);
  return (
    <Suspense fallback={<SearchFallback label={messages.common.loading} />}>
      <SearchExperience
        locale={locale}
        messages={{ common: messages.common, search: messages.search }}
      />
    </Suspense>
  );
}
