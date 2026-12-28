from __future__ import annotations

from dataclasses import dataclass

from app.modules.catalog.slugs import genre_slug


@dataclass(frozen=True)
class GenreDefinition:
    slug: str
    name_en: str
    name_fa: str


# Provider-independent canonical genres keyed by TMDB genre id. Mapping lives in
# sync code/config so provider IDs never leak into the canonical genre list.
TMDB_GENRES: dict[str, GenreDefinition] = {
    "12": GenreDefinition("adventure", "Adventure", "ماجراجویی"),
    "14": GenreDefinition("fantasy", "Fantasy", "فانتزی"),
    "16": GenreDefinition("animation", "Animation", "انیمیشن"),
    "18": GenreDefinition("drama", "Drama", "درام"),
    "27": GenreDefinition("horror", "Horror", "ترسناک"),
    "28": GenreDefinition("action", "Action", "اکشن"),
    "35": GenreDefinition("comedy", "Comedy", "کمدی"),
    "36": GenreDefinition("history", "History", "تاریخی"),
    "37": GenreDefinition("western", "Western", "وسترن"),
    "53": GenreDefinition("thriller", "Thriller", "دلهره‌آور"),
    "80": GenreDefinition("crime", "Crime", "جنایی"),
    "99": GenreDefinition("documentary", "Documentary", "مستند"),
    "878": GenreDefinition("science-fiction", "Science Fiction", "علمی تخیلی"),
    "9648": GenreDefinition("mystery", "Mystery", "معمایی"),
    "10402": GenreDefinition("music", "Music", "موسیقی"),
    "10749": GenreDefinition("romance", "Romance", "عاشقانه"),
    "10751": GenreDefinition("family", "Family", "خانوادگی"),
    "10752": GenreDefinition("war", "War", "جنگی"),
    "10759": GenreDefinition("action-adventure", "Action & Adventure", "اکشن و ماجراجویی"),
    "10762": GenreDefinition("kids", "Kids", "کودکان"),
    "10763": GenreDefinition("news", "News", "خبری"),
    "10764": GenreDefinition("reality", "Reality", "ریالیتی"),
    "10765": GenreDefinition("sci-fi-fantasy", "Sci-Fi & Fantasy", "علمی تخیلی و فانتزی"),
    "10766": GenreDefinition("soap", "Soap", "سوپ‌اپرا"),
    "10767": GenreDefinition("talk", "Talk", "گفت‌وگو"),
    "10768": GenreDefinition("war-politics", "War & Politics", "جنگ و سیاست"),
    "10770": GenreDefinition("tv-movie", "TV Movie", "فیلم تلویزیونی"),
}


def resolve_tmdb_genre(external_id: str, fallback_name: str | None) -> GenreDefinition:
    known = TMDB_GENRES.get(external_id)
    if known is not None:
        return known
    name = (fallback_name or "").strip() or f"Genre {external_id}"
    return GenreDefinition(
        slug=genre_slug(name, external_id=external_id),
        name_en=name,
        name_fa=name,
    )
