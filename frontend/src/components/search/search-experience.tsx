"use client";

import {
  useRouter,
  useSearchParams,
} from "next/navigation";
import {
  useMemo,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import {
  CircleAlert,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  SearchX,
  UserSearch,
  UserX,
  X,
} from "lucide-react";

import { PersonCard, PersonCardSkeleton } from "@/components/catalog/person-card";
import { TitleCard, TitleCardSkeleton } from "@/components/catalog/title-card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import type { Locale, Messages } from "@/i18n/config";
import type { MediaKind } from "@/lib/api/schemas";
import {
  useGenres,
  usePeopleResults,
  useTitleResults,
} from "@/lib/api/hooks";
import { formatNumber, interpolate } from "@/lib/format";
import {
  hasTitleCriteria,
  MAX_QUERY_LENGTH,
  MAX_YEAR,
  MIN_YEAR,
  parseSearchParams,
  RESULTS_PAGE_SIZE,
  serializeSearchState,
  validateSearchState,
  type SearchMode,
  type SearchState,
  type SearchValidationIssue,
} from "@/lib/search-params";
import { cn } from "@/lib/utils";

type SearchMessages = Pick<Messages, "common" | "search">;

type SearchExperienceProps = {
  locale: Locale;
  messages: SearchMessages;
};

const DEFAULT_STATE: SearchState = {
  mode: "titles",
  q: "",
  kind: "",
  genre: "",
  yearFrom: "",
  yearTo: "",
  minRating: "",
  language: "",
  sort: "popularity",
};

const RATING_OPTIONS = ["5", "6", "7", "8", "9"] as const;
const RESULTS_GRID_CLASS =
  "grid grid-cols-2 gap-x-4 gap-y-7 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6";

function normalizeState(state: SearchState): SearchState {
  const q = state.q.trim();
  if (state.mode === "people") {
    return {
      mode: "people",
      q,
      kind: "",
      genre: "",
      yearFrom: "",
      yearTo: "",
      minRating: "",
      language: "",
      sort: "relevance",
    };
  }
  return {
    mode: "titles",
    q,
    kind: state.kind,
    genre: state.genre.trim(),
    yearFrom: state.yearFrom.trim(),
    yearTo: state.yearTo.trim(),
    minRating: state.minRating.trim(),
    language: state.language.trim(),
    sort: state.sort === "relevance" && q === "" ? "popularity" : state.sort,
  };
}

function buildSearchHref(locale: Locale, state: SearchState): string {
  const query = serializeSearchState(state);
  return query ? `/${locale}/search?${query}` : `/${locale}/search`;
}

function issueMessage(
  issue: SearchValidationIssue,
  results: SearchMessages["search"]["results"],
): string {
  switch (issue) {
    case "query":
      return results.invalidQuery;
    case "year_from":
    case "year_to":
      return results.invalidYear;
    case "year_range":
      return results.invalidYearRange;
    case "language":
      return results.invalidLanguage;
    case "rating":
      return results.invalidRating;
  }
}

export function SearchExperience({ locale, messages }: SearchExperienceProps) {
  const searchParams = useSearchParams();
  const searchParamsString = searchParams.toString();

  return (
    <SearchExperienceInner
      key={searchParamsString}
      locale={locale}
      messages={messages}
      searchParamsString={searchParamsString}
    />
  );
}

function SearchExperienceInner({
  locale,
  messages,
  searchParamsString,
}: SearchExperienceProps & { searchParamsString: string }) {
  const router = useRouter();
  const urlState = useMemo(
    () => parseSearchParams(new URLSearchParams(searchParamsString)),
    [searchParamsString],
  );

  const [form, setForm] = useState<SearchState>(urlState);
  const [submittedIssues, setSubmittedIssues] = useState<SearchValidationIssue[]>(
    [],
  );

  const urlIssues = useMemo(() => validateSearchState(urlState), [urlState]);
  const displayIssues = useMemo(
    () =>
      Array.from(
        new Set(submittedIssues.length > 0 ? submittedIssues : urlIssues),
      ),
    [submittedIssues, urlIssues],
  );

  const titlesEnabled = urlState.mode === "titles" && urlIssues.length === 0;
  const peopleEnabled =
    urlState.mode === "people" &&
    urlState.q.trim() !== "" &&
    urlIssues.length === 0;

  const titlesQuery = useTitleResults(locale, urlState, titlesEnabled);
  const peopleQuery = usePeopleResults(locale, urlState, peopleEnabled);
  const genresQuery = useGenres(
    locale,
    urlState.mode === "titles" || form.mode === "titles",
  );

  const genres = genresQuery.data?.items ?? [];
  const titleItems = titlesQuery.data?.pages.flatMap((page) => page.items) ?? [];
  const personItems = peopleQuery.data?.pages.flatMap((page) => page.items) ?? [];

  function navigate(next: SearchState) {
    router.push(buildSearchHref(locale, next), { scroll: false });
  }

  function updateForm(patch: Partial<SearchState>) {
    setSubmittedIssues([]);
    setForm((current) => {
      const next = { ...current, ...patch };
      if (patch.q !== undefined) {
        const wasEmpty = current.q.trim() === "";
        const isEmpty = patch.q.trim() === "";
        if (isEmpty && next.sort === "relevance") {
          next.sort = "popularity";
        } else if (wasEmpty && !isEmpty && next.sort === "popularity") {
          next.sort = "relevance";
        }
      }
      return next;
    });
  }

  function selectMode(mode: SearchMode) {
    const next = normalizeState({
      ...form,
      mode,
      sort:
        mode === "people"
          ? "relevance"
          : form.q.trim() !== ""
            ? form.sort
            : "popularity",
    });
    const issues = validateSearchState(next);
    setForm(next);
    if (issues.length > 0) {
      setSubmittedIssues(issues);
      return;
    }
    setSubmittedIssues([]);
    navigate(next);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = normalizeState(form);
    const issues = validateSearchState(next);
    setForm(next);
    if (issues.length > 0) {
      setSubmittedIssues(issues);
      return;
    }
    setSubmittedIssues([]);
    navigate(next);
  }

  function handleClearQuery() {
    const next = normalizeState({
      ...form,
      q: "",
      sort: form.mode === "titles" ? "popularity" : form.sort,
    });
    const issues = validateSearchState(next);
    setForm(next);
    if (issues.length > 0) {
      setSubmittedIssues(issues);
      return;
    }
    setSubmittedIssues([]);
    navigate(next);
  }

  function resetAll() {
    setForm(DEFAULT_STATE);
    setSubmittedIssues([]);
    router.push(`/${locale}/search`, { scroll: false });
  }

  function ratingOptionLabel(value: string): string {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) {
      return value;
    }
    return interpolate(messages.search.filters.ratingOption, {
      value: formatNumber(numeric, locale, {
        maximumFractionDigits: 1,
        useGrouping: false,
      }),
    });
  }

  const ratingValues =
    form.minRating !== "" &&
    !(RATING_OPTIONS as readonly string[]).includes(form.minRating)
      ? [form.minRating, ...RATING_OPTIONS]
      : [...RATING_OPTIONS];
  const showRelevanceSort = form.q.trim() !== "";
  const genreIsCustom =
    form.genre !== "" && !genres.some((genre) => genre.slug === form.genre);
  const canReset = form.mode === "titles" || form.q !== "";

  const resultsHeading =
    urlState.mode === "people"
      ? messages.search.results.peopleHeading
      : urlState.q.trim() !== ""
        ? messages.search.results.titlesHeading
        : messages.search.results.browseHeading;

  function nextPageError() {
    return (
      <Alert
        variant="destructive"
        data-testid="catalog-next-page-error"
        className="mt-8 flex-col items-start gap-4 sm:flex-row sm:items-center"
      >
        <div className="flex items-start gap-3">
          <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" />
          <div className="space-y-1">
            <AlertTitle>{messages.search.results.errorTitle}</AlertTitle>
            <AlertDescription>{messages.search.results.errorDescription}</AlertDescription>
          </div>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="sm:ms-auto"
          onClick={() => void (urlState.mode === "people" ? peopleQuery.fetchNextPage() : titlesQuery.fetchNextPage())}
        >
          <RefreshCw aria-hidden="true" />
          {messages.common.retry}
        </Button>
      </Alert>
    );
  }

  return (
    <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 sm:py-12 lg:px-8">
      <header className="max-w-3xl">
        <p className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/[0.07] px-3 py-1 text-xs font-medium tracking-wide text-primary">
          <span aria-hidden="true" className="size-1.5 rounded-full bg-primary" />
          {messages.search.eyebrow}
        </p>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
          {messages.search.heading}
        </h1>
        <p className="mt-3 text-pretty text-sm leading-7 text-muted-foreground sm:text-base">
          {messages.search.intro}
        </p>
      </header>

      <form
        onSubmit={handleSubmit}
        className="mt-8 rounded-3xl border border-white/[0.08] bg-surface/70 p-4 shadow-xl shadow-black/20 sm:p-6"
      >
        <fieldset>
          <legend className="sr-only">{messages.search.tabsLabel}</legend>
          <div className="inline-flex rounded-full border border-white/10 bg-black/20 p-1">
            {(["titles", "people"] as const).map((mode) => {
              const active = form.mode === mode;
              return (
                <label
                  key={mode}
                  className={cn(
                    "cursor-pointer rounded-full px-4 py-1.5 text-sm font-medium transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring/60",
                    active
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  <input
                    type="radio"
                    name="search-mode"
                    value={mode}
                    checked={active}
                    onChange={() => selectMode(mode)}
                    className="sr-only"
                  />
                  {mode === "titles"
                    ? messages.search.tabs.titles
                    : messages.search.tabs.people}
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="mt-5 grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
          <div className="space-y-1.5">
            <label
              htmlFor="search-query"
              className="block text-sm font-medium text-foreground"
            >
              {messages.search.queryLabel}
            </label>
            <div className="relative">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute start-3.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                id="search-query"
                type="search"
                value={form.q}
                maxLength={MAX_QUERY_LENGTH}
                autoComplete="off"
                placeholder={messages.search.queryPlaceholder}
                onChange={(event: ChangeEvent<HTMLInputElement>) =>
                  updateForm({ q: event.target.value })
                }
                className="h-11 rounded-xl ps-10 pe-10 text-base [&::-webkit-search-cancel-button]:appearance-none"
              />
              {form.q !== "" ? (
                <button
                  type="button"
                  onClick={handleClearQuery}
                  aria-label={messages.search.clear}
                  title={messages.search.clear}
                  className="absolute end-2 top-1/2 flex size-7 -translate-y-1/2 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-white/10 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60"
                >
                  <X aria-hidden="true" className="size-4" />
                </button>
              ) : null}
            </div>
          </div>
          <Button
            type="submit"
            size="lg"
            className="h-11 rounded-xl px-6"
          >
            <Search aria-hidden="true" />
            {messages.search.submit}
          </Button>
        </div>

        {displayIssues.length > 0 ? (
          <Alert
            variant="destructive"
            data-testid="search-invalid-filters"
            className="mt-5"
          >
            <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" />
            <div className="space-y-1">
              <AlertTitle>{messages.search.results.invalidFiltersTitle}</AlertTitle>
              <AlertDescription>
                <ul className="list-inside list-disc space-y-1">
                  {displayIssues.map((issue) => (
                    <li key={issue}>{issueMessage(issue, messages.search.results)}</li>
                  ))}
                </ul>
              </AlertDescription>
            </div>
          </Alert>
        ) : null}

        {form.mode === "titles" ? (
          <fieldset className="mt-5 rounded-2xl border border-white/[0.07] bg-black/10 p-4">
            <legend className="px-1 text-xs font-semibold tracking-[0.12em] text-muted-foreground uppercase">
              {messages.search.filters.legend}
            </legend>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              <div className="space-y-1.5">
                <label
                  htmlFor="search-kind"
                  className="block text-xs font-medium text-muted-foreground"
                >
                  {messages.search.filters.kind}
                </label>
                <Select
                  id="search-kind"
                  value={form.kind}
                  onChange={(event) =>
                    updateForm({ kind: event.target.value as "" | MediaKind })
                  }
                >
                  <option value="">{messages.search.filters.kindAll}</option>
                  <option value="movie">{messages.common.movie}</option>
                  <option value="tv_show">{messages.common.tvShow}</option>
                </Select>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="search-genre"
                  className="block text-xs font-medium text-muted-foreground"
                >
                  {messages.search.filters.genre}
                </label>
                <Select
                  id="search-genre"
                  value={form.genre}
                  onChange={(event) => updateForm({ genre: event.target.value })}
                >
                  <option value="">{messages.search.filters.genreAll}</option>
                  {genreIsCustom ? (
                    <option value={form.genre}>{form.genre}</option>
                  ) : null}
                  {genres.map((genre) => (
                    <option key={genre.id} value={genre.slug}>
                      {genre.name}
                    </option>
                  ))}
                </Select>
                {genresQuery.isError ? (
                  <p className="flex flex-wrap items-center gap-1.5 text-xs text-warning">
                    <span>{messages.search.filters.genresError}</span>
                    <button
                      type="button"
                      onClick={() => void genresQuery.refetch()}
                      className="rounded-sm font-medium underline underline-offset-4 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60"
                    >
                      {messages.common.retry}
                    </button>
                  </p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="search-year-from"
                  className="block text-xs font-medium text-muted-foreground"
                >
                  {messages.search.filters.yearFrom}
                </label>
                <Input
                  id="search-year-from"
                  inputMode="numeric"
                  autoComplete="off"
                  maxLength={4}
                  placeholder={formatNumber(MIN_YEAR, locale, { useGrouping: false })}
                  value={form.yearFrom}
                  onChange={(event) =>
                    updateForm({
                      yearFrom: event.target.value.replace(/\D/g, "").slice(0, 4),
                    })
                  }
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="search-year-to"
                  className="block text-xs font-medium text-muted-foreground"
                >
                  {messages.search.filters.yearTo}
                </label>
                <Input
                  id="search-year-to"
                  inputMode="numeric"
                  autoComplete="off"
                  maxLength={4}
                  placeholder={formatNumber(MAX_YEAR, locale, { useGrouping: false })}
                  value={form.yearTo}
                  onChange={(event) =>
                    updateForm({
                      yearTo: event.target.value.replace(/\D/g, "").slice(0, 4),
                    })
                  }
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="search-min-rating"
                  className="block text-xs font-medium text-muted-foreground"
                >
                  {messages.search.filters.minRating}
                </label>
                <Select
                  id="search-min-rating"
                  value={form.minRating}
                  onChange={(event) => updateForm({ minRating: event.target.value })}
                >
                  <option value="">{messages.search.filters.ratingAny}</option>
                  {ratingValues.map((value) => (
                    <option key={value} value={value}>
                      {ratingOptionLabel(value)}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="search-language"
                  className="block text-xs font-medium text-muted-foreground"
                >
                  {messages.search.filters.language}
                </label>
                <Input
                  id="search-language"
                  autoComplete="off"
                  autoCapitalize="off"
                  spellCheck={false}
                  maxLength={10}
                  placeholder={messages.search.filters.languagePlaceholder}
                  value={form.language}
                  onChange={(event) => updateForm({ language: event.target.value })}
                  dir="ltr"
                  className="text-start"
                />
              </div>

              <div className="space-y-1.5 sm:col-span-2 lg:col-span-1">
                <label
                  htmlFor="search-sort"
                  className="block text-xs font-medium text-muted-foreground"
                >
                  {messages.search.filters.sort}
                </label>
                <Select
                  id="search-sort"
                  value={form.sort}
                  onChange={(event) =>
                    updateForm({
                      sort: event.target.value as SearchState["sort"],
                    })
                  }
                >
                  {showRelevanceSort ? (
                    <option value="relevance">
                      {messages.search.filters.sortRelevance}
                    </option>
                  ) : null}
                  <option value="popularity">
                    {messages.search.filters.sortPopularity}
                  </option>
                  <option value="rating">{messages.search.filters.sortRating}</option>
                  <option value="release_date">
                    {messages.search.filters.sortReleaseDate}
                  </option>
                </Select>
              </div>
            </div>
          </fieldset>
        ) : null}

        <div className="mt-5 flex flex-wrap items-center justify-end gap-2">
          {canReset ? (
            <Button type="button" variant="ghost" size="sm" onClick={resetAll}>
              <RotateCcw aria-hidden="true" />
              {messages.search.results.resetAction}
            </Button>
          ) : null}
          <Button type="submit" variant="secondary" size="sm">
            <Search aria-hidden="true" />
            {messages.search.submit}
          </Button>
        </div>
      </form>

      {urlIssues.length === 0 ? (
        <section aria-labelledby="search-results-heading" className="mt-10">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2
              id="search-results-heading"
              className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl"
            >
              {resultsHeading}
            </h2>
          </div>

          {urlState.mode === "titles" ? (
            <div className="mt-6">
              {titlesQuery.isPending ? (
                <div>
                  <span role="status" className="sr-only">
                    {messages.search.results.loadingLabel}
                  </span>
                  <ul aria-hidden="true" className={RESULTS_GRID_CLASS}>
                    {Array.from({ length: 12 }, (_, index) => (
                      <li key={index}>
                        <TitleCardSkeleton />
                      </li>
                    ))}
                  </ul>
                </div>
              ) : titlesQuery.isError ? (
                <Alert
                  variant="destructive"
                  data-testid="catalog-error"
                  className="flex-col items-start gap-4 sm:flex-row sm:items-center"
                >
                  <div className="flex items-start gap-3">
                    <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" />
                    <div className="space-y-1">
                      <AlertTitle>{messages.search.results.errorTitle}</AlertTitle>
                      <AlertDescription>
                        {messages.search.results.errorDescription}
                      </AlertDescription>
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="sm:ms-auto"
                    onClick={() => void titlesQuery.refetch()}
                  >
                    <RefreshCw aria-hidden="true" />
                    {messages.common.retry}
                  </Button>
                </Alert>
              ) : titleItems.length === 0 ? (
                <EmptyState
                  testId="search-empty"
                  headingLevel="h3"
                  icon={<SearchX />}
                  title={
                    hasTitleCriteria(urlState)
                      ? messages.search.results.emptyTitle
                      : messages.search.results.emptyQueryTitle
                  }
                  description={
                    hasTitleCriteria(urlState)
                      ? messages.search.results.emptyDescription
                      : messages.search.results.emptyQueryDescription
                  }
                  action={
                    hasTitleCriteria(urlState) ? (
                      <Button type="button" variant="outline" onClick={resetAll}>
                        <RotateCcw aria-hidden="true" />
                        {messages.search.results.resetAction}
                      </Button>
                    ) : undefined
                  }
                />
              ) : (
                <>
                  <ul
                    aria-busy={titlesQuery.isFetching}
                    className={RESULTS_GRID_CLASS}
                  >
                    {titleItems.map((title) => (
                      <li key={title.id}>
                        <TitleCard
                          title={title}
                          locale={locale}
                          common={messages.common}
                        />
                      </li>
                    ))}
                  </ul>
                  {titlesQuery.isFetchNextPageError ? (
                    nextPageError()
                  ) : titlesQuery.hasNextPage ? (
                    <div className="mt-10 flex justify-center">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => void titlesQuery.fetchNextPage()}
                        disabled={titlesQuery.isFetchingNextPage}
                      >
                        {titlesQuery.isFetchingNextPage ? (
                          <Loader2 aria-hidden="true" className="animate-spin" />
                        ) : null}
                        {titlesQuery.isFetchingNextPage
                          ? messages.common.loading
                          : messages.search.results.loadMore}
                      </Button>
                    </div>
                  ) : titleItems.length >= RESULTS_PAGE_SIZE ? (
                    <p className="mt-10 text-center text-xs text-muted-foreground">
                      {messages.search.results.endOfResults}
                    </p>
                  ) : null}
                </>
              )}
            </div>
          ) : urlState.q.trim() === "" ? (
            <div className="mt-6">
              <EmptyState
                testId="people-query-empty"
                headingLevel="h3"
                icon={<UserSearch />}
                title={messages.search.results.peopleQueryEmptyTitle}
                description={messages.search.results.peopleQueryEmptyDescription}
              />
            </div>
          ) : (
            <div className="mt-6">
              {peopleQuery.isPending ? (
                <div>
                  <span role="status" className="sr-only">
                    {messages.search.results.loadingLabel}
                  </span>
                  <ul aria-hidden="true" className={RESULTS_GRID_CLASS}>
                    {Array.from({ length: 12 }, (_, index) => (
                      <li key={index}>
                        <PersonCardSkeleton />
                      </li>
                    ))}
                  </ul>
                </div>
              ) : peopleQuery.isError ? (
                <Alert
                  variant="destructive"
                  data-testid="catalog-error"
                  className="flex-col items-start gap-4 sm:flex-row sm:items-center"
                >
                  <div className="flex items-start gap-3">
                    <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" />
                    <div className="space-y-1">
                      <AlertTitle>{messages.search.results.errorTitle}</AlertTitle>
                      <AlertDescription>
                        {messages.search.results.errorDescription}
                      </AlertDescription>
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="sm:ms-auto"
                    onClick={() => void peopleQuery.refetch()}
                  >
                    <RefreshCw aria-hidden="true" />
                    {messages.common.retry}
                  </Button>
                </Alert>
              ) : personItems.length === 0 ? (
                <EmptyState
                  testId="people-empty"
                  headingLevel="h3"
                  icon={<UserX />}
                  title={messages.search.results.peopleEmptyTitle}
                  description={messages.search.results.peopleEmptyDescription}
                  action={
                    <Button type="button" variant="outline" onClick={resetAll}>
                      <RotateCcw aria-hidden="true" />
                      {messages.search.results.resetAction}
                    </Button>
                  }
                />
              ) : (
                <>
                  <ul
                    aria-busy={peopleQuery.isFetching}
                    className={RESULTS_GRID_CLASS}
                  >
                    {personItems.map((person) => (
                      <li key={person.id}>
                        <PersonCard person={person} locale={locale} />
                      </li>
                    ))}
                  </ul>
                  {peopleQuery.isFetchNextPageError ? (
                    nextPageError()
                  ) : peopleQuery.hasNextPage ? (
                    <div className="mt-10 flex justify-center">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => void peopleQuery.fetchNextPage()}
                        disabled={peopleQuery.isFetchingNextPage}
                      >
                        {peopleQuery.isFetchingNextPage ? (
                          <Loader2 aria-hidden="true" className="animate-spin" />
                        ) : null}
                        {peopleQuery.isFetchingNextPage
                          ? messages.common.loading
                          : messages.search.results.loadMore}
                      </Button>
                    </div>
                  ) : personItems.length >= RESULTS_PAGE_SIZE ? (
                    <p className="mt-10 text-center text-xs text-muted-foreground">
                      {messages.search.results.endOfResults}
                    </p>
                  ) : null}
                </>
              )}
            </div>
          )}
        </section>
      ) : null}
    </div>
  );
}
