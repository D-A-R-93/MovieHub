import { z } from "zod";

export const mediaKindSchema = z.enum(["movie", "tv_show"]);
export type MediaKind = z.infer<typeof mediaKindSchema>;

export const genreSummarySchema = z.object({
  id: z.string(),
  slug: z.string(),
  name: z.string(),
  localized_locale: z.string(),
});

export const movieDetailsSchema = z.object({
  runtime_minutes: z.number().nullable(),
  budget: z.number().nullable(),
  revenue: z.number().nullable(),
});

export const tvShowDetailsSchema = z.object({
  last_air_date: z.string().nullable(),
  number_of_seasons: z.number().nullable(),
  number_of_episodes: z.number().nullable(),
  in_production: z.boolean(),
});

export const titleSummarySchema = z.object({
  id: z.string(),
  kind: mediaKindSchema,
  slug: z.string(),
  title: z.string(),
  original_title: z.string(),
  original_language: z.string(),
  status: z.string(),
  first_release_date: z.string().nullable(),
  popularity: z.number(),
  vote_average: z.number(),
  vote_count: z.number(),
  poster_url: z.string().nullable(),
  backdrop_url: z.string().nullable(),
  overview: z.string().nullable(),
  tagline: z.string().nullable(),
  localized_locale: z.string(),
});

export const titleDetailSchema = titleSummarySchema.extend({
  genres: z.array(genreSummarySchema),
  movie: movieDetailsSchema.nullable(),
  tv_show: tvShowDetailsSchema.nullable(),
});

export const personSummarySchema = z.object({
  id: z.string(),
  slug: z.string(),
  name: z.string(),
  original_name: z.string(),
  localized_locale: z.string(),
  known_for_department: z.string().nullable(),
  profile_url: z.string().nullable(),
  popularity: z.number(),
});

export const personDetailSchema = personSummarySchema.extend({
  biography: z.string().nullable(),
  birthday: z.string().nullable(),
  deathday: z.string().nullable(),
  place_of_birth: z.string().nullable(),
});

export const seasonSummarySchema = z.object({
  id: z.string(),
  title_id: z.string(),
  season_number: z.number(),
  name: z.string(),
  overview: z.string().nullable(),
  localized_locale: z.string(),
  air_date: z.string().nullable(),
  episode_count: z.number().nullable(),
  poster_url: z.string().nullable(),
});

export const episodeSummarySchema = z.object({
  id: z.string(),
  title_id: z.string(),
  season_id: z.string(),
  season_number: z.number(),
  episode_number: z.number(),
  name: z.string(),
  overview: z.string().nullable(),
  localized_locale: z.string(),
  air_date: z.string().nullable(),
  runtime_minutes: z.number().nullable(),
  still_url: z.string().nullable(),
});

export const creditPersonSchema = z.object({
  id: z.string(),
  slug: z.string(),
  name: z.string(),
  localized_locale: z.string(),
  profile_url: z.string().nullable(),
});

export const creditTitleSchema = z.object({
  id: z.string(),
  kind: mediaKindSchema,
  slug: z.string(),
  title: z.string(),
  localized_locale: z.string(),
  poster_url: z.string().nullable(),
  first_release_date: z.string().nullable(),
});

export const titleCreditItemSchema = z.object({
  id: z.string(),
  credit_type: z.string(),
  character_name: z.string().nullable(),
  job: z.string().nullable(),
  department: z.string().nullable(),
  billing_order: z.number().nullable(),
  person: creditPersonSchema,
});

export const personCreditItemSchema = z.object({
  id: z.string(),
  credit_type: z.string(),
  character_name: z.string().nullable(),
  job: z.string().nullable(),
  department: z.string().nullable(),
  billing_order: z.number().nullable(),
  title: creditTitleSchema,
});

export const externalRatingItemSchema = z.object({
  provider: z.string(),
  score: z.number(),
  max_score: z.number(),
  vote_count: z.number().nullable(),
  source_url: z.string().nullable(),
  fetched_at: z.string(),
});

export const videoItemSchema = z.object({
  id: z.string(),
  provider: z.string(),
  external_video_id: z.string(),
  video_type: z.string(),
  name: z.string().nullable(),
  language: z.string().nullable(),
  is_official: z.boolean(),
  published_at: z.string().nullable(),
  thumbnail_url: z.string().nullable(),
});

export const offerTypeSchema = z.enum(["flatrate", "rent", "buy", "free", "ads"]);
export type OfferType = z.infer<typeof offerTypeSchema>;

export const availabilityQualitySchema = z.enum(["sd", "hd", "uhd", "unknown"]);
export type AvailabilityQuality = z.infer<typeof availabilityQualitySchema>;

export const playbackIntegrationSchema = z.enum(["deep_link", "partner_api", "manual"]);
export type PlaybackIntegration = z.infer<typeof playbackIntegrationSchema>;

export const availabilityProviderSchema = z.object({
  id: z.string(),
  slug: z.string(),
  name: z.string(),
  logo_url: z.string().nullable(),
  homepage_url: z.string().nullable(),
  integration_type: playbackIntegrationSchema,
});

export const playbackPolicySchema = z.object({
  mode: playbackIntegrationSchema,
  playable: z.boolean(),
  embed_allowed: z.boolean(),
  watch_party_allowed: z.boolean(),
  session_required: z.boolean(),
});

export const availabilityOfferSchema = z.object({
  id: z.string(),
  provider: availabilityProviderSchema,
  region: z.string(),
  offer_type: offerTypeSchema,
  quality: availabilityQualitySchema,
  deep_link_url: z.string().nullable(),
  available_from: z.string().nullable(),
  available_to: z.string().nullable(),
  last_verified_at: z.string().nullable(),
  playback: playbackPolicySchema,
});

export const titleAvailabilitySchema = z.object({
  title_id: z.string(),
  region: z.string(),
  items: z.array(availabilityOfferSchema),
});

export function pageSchema<T extends z.ZodTypeAny>(item: T) {
  return z.object({
    items: z.array(item),
    next_cursor: z.string().nullable(),
  });
}

export const titlePageSchema = pageSchema(titleSummarySchema);
export const genrePageSchema = pageSchema(genreSummarySchema);
export const personPageSchema = pageSchema(personSummarySchema);
export const seasonPageSchema = pageSchema(seasonSummarySchema);
export const episodePageSchema = pageSchema(episodeSummarySchema);
export const titleCreditPageSchema = pageSchema(titleCreditItemSchema);
export const personCreditPageSchema = pageSchema(personCreditItemSchema);
export const externalRatingPageSchema = pageSchema(externalRatingItemSchema);
export const videoPageSchema = pageSchema(videoItemSchema);

export const apiErrorDetailSchema = z.object({
  location: z.string(),
  message: z.string(),
  type: z.string(),
});

export const apiErrorEnvelopeSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    request_id: z.string().nullable().optional(),
    details: z.array(apiErrorDetailSchema).optional(),
  }),
});

export type GenreSummary = z.infer<typeof genreSummarySchema>;
export type TitleSummary = z.infer<typeof titleSummarySchema>;
export type TitleDetail = z.infer<typeof titleDetailSchema>;
export type PersonSummary = z.infer<typeof personSummarySchema>;
export type PersonDetail = z.infer<typeof personDetailSchema>;
export type SeasonSummary = z.infer<typeof seasonSummarySchema>;
export type EpisodeSummary = z.infer<typeof episodeSummarySchema>;
export type TitleCreditItem = z.infer<typeof titleCreditItemSchema>;
export type PersonCreditItem = z.infer<typeof personCreditItemSchema>;
export type ExternalRatingItem = z.infer<typeof externalRatingItemSchema>;
export type VideoItem = z.infer<typeof videoItemSchema>;
export type TitlePage = z.infer<typeof titlePageSchema>;
export type GenrePage = z.infer<typeof genrePageSchema>;
export type PersonPage = z.infer<typeof personPageSchema>;
export type SeasonPage = z.infer<typeof seasonPageSchema>;
export type EpisodePage = z.infer<typeof episodePageSchema>;
export type TitleCreditPage = z.infer<typeof titleCreditPageSchema>;
export type PersonCreditPage = z.infer<typeof personCreditPageSchema>;
export type ExternalRatingPage = z.infer<typeof externalRatingPageSchema>;
export type VideoPage = z.infer<typeof videoPageSchema>;
export type ApiErrorDetail = z.infer<typeof apiErrorDetailSchema>;
export type AvailabilityProvider = z.infer<typeof availabilityProviderSchema>;
export type PlaybackPolicy = z.infer<typeof playbackPolicySchema>;
export type AvailabilityOffer = z.infer<typeof availabilityOfferSchema>;
export type TitleAvailability = z.infer<typeof titleAvailabilitySchema>;

