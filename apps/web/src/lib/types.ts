// Mirrors services/api/app/schemas.py by hand.
// When a Pydantic schema changes, change this file in the same commit.

export interface Movie {
  id: number;
  title: string;
  release_date: string | null;
  runtime_minutes: number | null;
  overview: string | null;
  poster_path: string | null;
  /** Every film carries it: the Home hero shows the top picks' backdrops. */
  backdrop_path: string | null;
  /** TMDB's names, alphabetical: a poster that cannot load shows the first one. */
  genres: string[];
}

/**
 * Where the match places the film in the catalogue for this user (FR-5, TZ 1.13): one of
 * their N closest ("strong"), or in their closest share ("good"). This is what the UI
 * shows; `match` stays in the responses for ordering and checking by hand, not for display.
 */
export type MatchBand = "strong" | "good";

/**
 * Which side the named traits fall on (FR-5, TZ 1.27). One rule measures how far the film
 * sits from the taste on each trait: "reason" means it sits at the viewer's own level on a
 * trait they have a definite taste for, "difference" that it sits far from them, far enough
 * to say so. Reasons win, so a film with any reason never reports differences, and a film
 * with neither says nothing.
 */
export type TraitSide = "reason" | "difference";

export interface TraitScores {
  scores: Record<string, number>;
  summary: string | null;
}

export interface MovieDetail extends Movie {
  traits: TraitScores | null;
  genres: string[];
  director: string | null;
  cast: string[];
  /** The caller's match (FR-5). Null signed out, or without traits or taste. Not shown. */
  match: number | null;
  /** The caller's match band; null outside both bands, or without a match. */
  band: MatchBand | null;
  /** Trait keys worth naming, strongest first; empty when none is. */
  named_traits: string[];
  /** Which side `named_traits` falls on; null exactly when `named_traits` is empty. */
  trait_side: TraitSide | null;
  /** Explicit or extreme: in no list, and the page warns before it shows (Phase 5). */
  sensitive: boolean;
}

export interface Recommendation {
  movie: Movie;
  /** 0-100, computed from trait distance. Not shown. */
  match: number;
  band: MatchBand | null;
  /** Trait keys worth naming, strongest first; empty when none is. */
  named_traits: string[];
  /** Which side `named_traits` falls on; null exactly when `named_traits` is empty. */
  trait_side: TraitSide | null;
  explanation: string | null;
}

export interface MovieDna {
  /** The taste vector by trait key, 0-100. Empty until a scored film is liked. */
  scores: Record<string, number>;
  /** AI summary. Not generated yet (backlog): always null. */
  summary: string | null;
  rating_count: number;
  /** Ratings still needed before the DNA shows. */
  ratings_needed: number;
  average_rating: number | null;
  /** The genre on most of the user's rated films. */
  top_genre: string | null;
}

// Mirrors app.schemas.Lang. English is the default (TZ 1.8).
export type Lang = "en" | "uz" | "ru";

export type SectionKey = "for_you" | "because_you_loved" | "under_90" | "outside_usual";

/** One row of recommendations. The client turns `key` into a title in the user's language. */
export interface Section {
  key: SectionKey;
  /** The film in "Because you loved {film}"; null otherwise. */
  seed: Movie | null;
  items: Recommendation[];
}

export interface Recommendations {
  status: "ok" | "not_enough_data";
  /** Ratings still needed before recommendations. */
  ratings_needed: number;
  sections: Section[];
}

/** Why there is no sentence. Mirrors app/schemas.py ExplanationReason. */
export type ExplanationReason =
  | "no_generator"
  | "daily_cap"
  | "no_taste"
  | "no_traits"
  | "nothing_named"
  | "failed"
  | "rejected";

export interface Explanation {
  movie_id: number;
  lang: Lang;
  /** Null when there is none to give; `reason` says why. */
  text: string | null;
  /** Why `text` is null; null when there is a text. */
  reason: ExplanationReason | null;
}

export interface DismissalIn {
  movie_id: number;
}

export interface Me {
  id: string;
  created_at: string;
  rating_count: number;
  ratings_needed: number;
  has_taste_profile: boolean;
  taste_updated_at: string | null;
  /** The client shows the data notice until it is accepted (ADR 0004, the alpha). */
  data_notice_required: boolean;
  /** When this user accepted it; null: not yet. */
  data_notice_accepted_at: string | null;
  /**
   * The server offers the assistant (ASSISTANT_ENABLED); the web's navigation entry and
   * /assistant route and the Android app's tab follow it (lib/useAssistantEnabled.ts).
   * Optional: an API from before this field omits it (the apps read that as off).
   */
  assistant_enabled?: boolean;
}

/** GET /me/export — mirrors DataExportOut: everything the app holds for the caller. */
export interface DataExport {
  /** e.g. "movie-match-export/1" */
  format: string;
  exported_at: string;
  user_id: string;
  /** The sign-in record (email, created_at, last_sign_in_at); null when there is none. */
  account: Record<string, unknown> | null;
  /** Every table holding the caller's rows, by table name; empty lists included. */
  tables: Record<string, Record<string, unknown>[]>;
  /** Titles of the films the rows mention, by id. */
  movies: Record<string, string>;
}

export interface RatingIn {
  movie_id: number;
  /** 0.5 .. 10.0 */
  score: number;
  /** Trait keys, no repeats. */
  liked_aspects?: string[];
}

export interface Rating {
  movie_id: number;
  score: number;
  liked_aspects: string[];
  /** When the score was last set. */
  rated_at: string;
}

export interface WatchlistIn {
  movie_id: number;
}

export interface WatchlistItem {
  movie: Movie;
  added_at: string;
  watched_at: string | null;
  /** The caller's match; null without traits or taste. Not shown. */
  match: number | null;
  band: MatchBand | null;
}

// --- closed alpha (Phase 5) -------------------------------------------------------------

/** Where a recommendation was shown. Mirrors app.services.events.Source. */
export type EventSource = SectionKey | "assistant";
export type OnboardingStep = "pick" | "rate" | "done";

/** One event the client sends (POST /events). Mirrors app.schemas.EventIn. */
export type ClientEvent =
  | { type: "recommendation_shown" | "recommendation_clicked"; at: string; movie_id: number; source: EventSource }
  | { type: "onboarding_step"; at: string; step: OnboardingStep };

/** The four chips under "Not right?". Mirrors app.services.feedback.Reason. */
export type FeedbackReason = "seen" | "not_my_genre" | "too_old" | "other";

/** POST /feedback. Mirrors app.schemas.FeedbackIn. */
export interface FeedbackIn {
  movie_id: number;
  source: EventSource;
  reason?: FeedbackReason | null;
}

// --- assistant (FR-8): POST /assistant/chat, a Server-Sent Events stream ----------------

/** Mirrors app.schemas.AssistantChatIn. */
export interface AssistantChatIn {
  /** 1-500 characters, not blank. */
  message: string;
  lang: Lang;
  /** Forget the earlier turns before this message. */
  new_conversation?: boolean;
}

/** A film inside an answer (event `card`). Mirrors app.schemas.AssistantCardOut. */
export interface AssistantCard {
  movie: Movie;
  /** The caller's match, as on the film page. Not shown. */
  match: number;
  band: MatchBand | null;
}

/** The 429 body when the day's messages are used up. Mirrors app.schemas.AssistantLimitOut. */
export interface AssistantLimit {
  detail: string;
  limit: number;
  /** ISO time, the next UTC midnight. */
  resets_at: string;
}

/** `refusal`: the client shows its own fixed text. Mirrors the router's event payloads. */
export type AssistantRefusalReason = "off_topic" | "leak";
/** "timeout": the answer did not come in time; the client says the assistant is busy. */
export type AssistantErrorReason = "failed" | "blocked" | "timeout";

/** One event of the stream, in the order the API sends them (app/routers/assistant.py). */
export type AssistantEvent =
  | { type: "text"; text: string }
  | { type: "card"; card: AssistantCard }
  | { type: "followups"; items: string[] }
  | { type: "refusal"; reason: AssistantRefusalReason }
  | { type: "error"; reason: AssistantErrorReason }
  /** A model call broke off and runs again: drop what this answer showed. */
  | { type: "reset" }
  | { type: "done" };
