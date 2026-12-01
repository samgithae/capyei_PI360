/** What the learner's journey API returns (apps/referrals/services.learner_journey). */
export interface JourneyItem {
  id: string;
  opportunity: string;
  employer: string;
  kind: string;
  location: string;
  stage: string;
  stage_label: string;
  ended: boolean;
  referred_at: string | null;
  updated_at: string;
  reached: string[];
  interview: { at: string; place: string; note: string } | null;
}
export interface Journey {
  steps: { key: string; label: string }[];
  counts: {
    referred: number;
    interview: number;
    selected: number;
    placed: number;
  };
  latest: JourneyItem | null;
  items: JourneyItem[];
}
export interface JourneyDetail extends JourneyItem {
  description: string;
  start_date: string | null;
  closing_date: string | null;
  timeline: { label: string; at: string }[];
}
/** One of the youth's own updates: a referral step, registration confirmed, or a CV check. */
export interface Notice {
  kind: string;
  text: string;
  at: string;
  link: string;
  referral_id?: string;
  new: boolean;
}
export interface Notices {
  unread: number;
  items: Notice[];
}
export interface MyPlacement {
  placements: {
    id: string;
    employer: string;
    designation: string;
    pathway: string;
    start_date: string | null;
    end_date: string | null;
    running: boolean;
    exit_feedback: { rating: number; comment: string; given_on: string } | null;
    can_give_feedback: boolean;
    can_rate_leaving: boolean;
  }[];
  referrals: {
    id: string;
    employer: string;
    designation: string;
    kind: string;
    location: string;
    start_date: string | null;
    placed_on: string | null;
  }[];
}
