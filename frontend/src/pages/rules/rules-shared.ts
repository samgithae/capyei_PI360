import { useQueryClient } from '@tanstack/react-query';

// Types for the rules API (T-047). The shapes mirror backend/apps/intelligence/views.py.

export interface VersionSummary {
  id: string;
  number: number;
  status: string;
  status_label: string;
  change_notes: string;
  factors: number;
  waiting: number; // parameters still waiting for a decision
  created_by: string;
  created_at: string | null;
  approved_by: string;
  approved_at: string | null;
  effective_from: string | null;
  retired_at: string | null;
  used: boolean;
}

export interface RuleSet {
  id: string;
  module: string;
  module_label: string;
  code: string;
  name: string;
  purpose: string;
  active: VersionSummary | null;
  latest: VersionSummary | null;
  version_count: number;
  /** When the version in force is next due a look; null when nothing is in force. */
  review: { due_on: string; overdue: boolean } | null;
}

export interface RuleSetDetail extends RuleSet {
  versions: VersionSummary[];
}

export interface Factor {
  code: string;
  label: string;
  type?: string;
  operator: string;
  field: string;
  value: unknown;
  mandatory?: boolean;
  mandatory_from_requirement?: boolean;
  weight?: number | { param: string };
  unknown_policy?: string;
  max_age_days?: number;
  enabled?: boolean;
  informational?: boolean;
  note?: string;
}

export interface Parameter {
  label?: string;
  value: unknown;
  approved?: boolean;
  decision?: string;
  unit?: string;
  note?: string;
}

export interface Definition {
  factors?: Factor[];
  parameters?: Record<string, Parameter>;
  notes?: string;
}

export type StepName =
  | 'submit'
  | 'return'
  | 'approve'
  | 'activate'
  | 'deactivate'
  | 'clone';

export interface VersionDetail extends VersionSummary {
  rule_set: {
    id: string;
    code: string;
    name: string;
    module: string;
    module_label: string;
  };
  definition: Definition;
  definition_hash: string;
  problems: { path: string; message: string }[];
  unapproved: string[];
  submitted_by: string;
  submitted_at: string | null;
  activated_by: string;
  cloned_from: number | null;
  // What this user may do to this version now (the server decides from status + permission).
  actions: (StepName | 'edit' | 'discard')[];
}

export interface Operator {
  code: string;
  label: string;
  expects: string;
}

export const MODULES = [
  { id: 'A', name: 'Module A: placement support priority' },
  { id: 'B', name: 'Module B: opportunity compatibility' },
  { id: 'C', name: 'Module C: employer reliability' },
];

export const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString() : '';

/** A rule value as text a reviewer can read: 30, "open", [1, 5], {"skill": ...}. */
export function show(value: unknown): string {
  if (value === null || value === undefined) return 'not set';
  if (typeof value === 'string') return value;
  return JSON.stringify(value);
}

/** Plain names for the data a factor reads. Unknown fields fall back to readable words. */
const FIELD_LABELS: Record<string, string> = {
  'participant.open_readiness_gaps': 'Open readiness gaps',
  'participant.unsuccessful_referrals_in_window': 'Recent unsuccessful referrals',
  'participant.oldest_open_document_barrier_on': 'Oldest open documentation barrier',
  'participant.last_transition_on': 'Last transition (end of training or job)',
  'participant.education_level': "Youth's education level",
  'participant.skills': "Youth's skills",
  'participant.experience_months': "Youth's experience (months)",
  'participant.location': "Youth's location",
  'participant.available_from': 'Date the youth is available from',
  'participant.interest_sectors': 'Sectors the youth is interested in',
  'participant.acceptable_work_patterns': 'Work patterns the youth accepts',
  'participant.competency_average': 'Trainer competency assessment average',
  'opportunity.required_education_level': "the opportunity's required education level",
  'opportunity.required_skill': "the opportunity's required skill",
  'opportunity.required_experience_months': "the opportunity's required experience",
  'opportunity.location_within': "the opportunity's location",
  'opportunity.start_date': "the opportunity's start date",
  'opportunity.sector': "Opportunity's sector",
  'opportunity.work_pattern': "Opportunity's work pattern",
  'employer.referrals_sent_in_window': 'Referrals sent in the period',
  'employer.referrals_answered_in_window': 'Referrals answered in the period',
  'employer.placements_due_for_early_follow_up': 'Placements due an early follow-up',
  'employer.feedback_in_window': 'Feedback received in the period',
};

/** A data field as words a reviewer understands, e.g. "Youth's skills". */
export function fieldLabel(field: string): string {
  if (FIELD_LABELS[field]) return FIELD_LABELS[field];
  const words = field
    .replace(/^participant\./, 'youth ')
    .replace(/[._]+/g, ' ')
    .trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** A parameter's name as shown to people: its label, or the name in plain words. */
export function paramLabel(name: string, d: Definition): string {
  return d.parameters?.[name]?.label || name.replace(/_/g, ' ');
}

/** What a factor is compared with: a fixed value, a setting, or another field. */
export function expected(f: Factor, d: Definition): string {
  const v = f.value;
  if (v && typeof v === 'object' && !Array.isArray(v)) {
    const ref = v as Record<string, unknown>;
    const keys = Object.keys(ref);
    if (keys.length === 1 && typeof ref.param === 'string') {
      const p = d.parameters?.[ref.param];
      const unit = p?.unit ? ` ${p.unit}` : '';
      return p && p.value !== null && p.value !== undefined
        ? `${show(p.value)}${unit}`
        : `not set yet (${paramLabel(ref.param, d)})`;
    }
    if (keys.length === 1 && typeof ref.field === 'string')
      return fieldLabel(ref.field);
  }
  return show(v);
}

/** A factor's weight: a number, or "not set yet" while its setting has no value. */
export function weightText(f: Factor, d: Definition): string {
  const w = f.weight ?? 1;
  if (typeof w === 'number') return String(w);
  const p = d.parameters?.[w.param];
  return p && p.value !== null && p.value !== undefined
    ? show(p.value)
    : 'not set yet';
}

// Notes written while the rules were being designed. They point at internal decision and task
// numbers that mean nothing to users. Stored versions cannot be edited once used, so the plain
// wording is applied when they are shown. Keys are the original sentences.
const NOTE_REWRITES: [string, string][] = [
  ['Which items count is part of D-026.', ''],
  [
    'Referrals closed as rejected or no response in the last theta_window days.',
    'Referrals closed as rejected or with no response within the counting period.',
  ],
  ['Which close reasons count is part of D-026; the stage list is D-037.', ''],
  ['Barrier types are part of D-026.', ''],
  ['The start event is part of D-026.', ''],
  [
    'No priority bands and no risk score unless D-026 asks for them.',
    'There are no priority bands and no risk score.',
  ],
  ['A YDM factor is not included; it can be added only after D-001 and D-026.', ''],
  ['A YDM factor is not included; it can be added only after D-001 and D-008.', ''],
  [
    'Mandatory or preferred as each opportunity says (D-008).',
    'Each opportunity says whether this is mandatory or preferred.',
  ],
  ['Whether this is mandatory or preferred is D-008.', ''],
  [
    'Verified and self-reported values are shown apart.',
    'Verified and self-reported values are shown separately.',
  ],
  [
    'A skill below the level asked for counts in part.',
    'A skill below the level asked for earns partial credit.',
  ],
  ['The skills list is D-038.', ''],
  [
    'Uses theta_distance_km.',
    'Uses the distance set under "Distance that counts as near the workplace".',
  ],
  ['Needs location codes with coordinates (D-038).', 'Needs locations with map coordinates.'],
  [
    'A submitted assessment adds up to w_competency points to the ranking, scaled by the average out of 5 (D-076).',
    'A submitted assessment adds extra ranking points, scaled by the average score out of 5.',
  ],
  [
    'Preferred factors give a score and a coverage figure; CAP-YEI may prefer a simple count of factors met (D-009).',
    'Preferred factors give a score and a coverage figure.',
  ],
  [
    'The trainer competency assessment is not a factor: its weight w_competency only adds ranking points (D-076).',
    'The trainer competency assessment is not a factor: it only adds ranking points.',
  ],
  [
    "Shown only when this count reaches theta_min; otherwise 'insufficient evidence'.",
    "Shown only when there are enough records; otherwise shown as 'insufficient evidence'.",
  ],
  ["'No response' follows D-037.", ''],
  ['The verification rule is part of D-013.', ''],
  ['There is no overall score unless D-027 decides otherwise.', 'There is no overall score.'],
  [
    'First draft for product owner review (T-048). Structure only: every threshold and weight waits for a decision.',
    'First draft for review. Every threshold and weight still needs a value.',
  ],
];

/** Rule text without internal references: known design notes get their plain wording, and
 * any leftover decision or task number such as "(D-008)" or "T-048" is removed. */
export function plainNote(text: string | undefined | null): string {
  if (!text) return '';
  let out = text.replace(/\s+/g, ' ');
  for (const [from, to] of NOTE_REWRITES) out = out.split(from).join(to);
  out = out
    // "(D-008)", "(D-076, B18)", "(T-048)", "(doc 07 §3)"
    .replace(/\s*\((?:[A-Z]-\d{3}|doc \d+)[^)]*\)/g, '')
    // a bare "D-008" left in a sentence
    .replace(/\s*\b[DT]-\d{3}\b/g, '')
    .replace(/\s+([.,;:])/g, '$1')
    .replace(/\s{2,}/g, ' ')
    .trim();
  return out;
}

/** After any change to a rule version, refetch every rules query (list, set, version, history). */
export function useRefreshRules() {
  const qc = useQueryClient();
  return () =>
    Promise.all(
      ['rules', 'rule-set', 'rule-version', 'rule-version-history'].map((k) =>
        qc.invalidateQueries({ queryKey: [k] }),
      ),
    );
}

/** Text typed for a parameter value: a number, a list or object as JSON, or plain text. */
export function parseValue(text: string): unknown {
  const t = text.trim();
  if (!t) return null;
  try {
    return JSON.parse(t);
  } catch {
    return t;
  }
}

/** The text shown in a box for a parameter value (empty while undecided). */
export function valueText(value: unknown): string {
  if (value === null || value === undefined) return '';
  return typeof value === 'string' ? value : JSON.stringify(value);
}

/** Name of the parameter that holds a factor's weight, if it uses one. */
export const weightParam = (f: Factor): string | null =>
  f.weight && typeof f.weight === 'object' ? f.weight.param : null;

/** Plain-language choices for what to do when a youth's data is missing. */
export const MISSING_CHOICES = [
  {
    id: 'flag',
    name: 'Flag for staff review',
    hint: 'Mark the check as unknown and ask an officer to confirm the information. Never counts as a fail.',
  },
  {
    id: 'exclude',
    name: 'Leave this check out',
    hint: 'Work out the result without this check and show how much information was available.',
  },
];
