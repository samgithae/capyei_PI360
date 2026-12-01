import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { CvEditor } from '../cv/cv-editor';
import {
  cvPaths,
  type CvDoc,
  type CvProfileData,
  type Experience,
  type Fact,
} from '../cv/cv-types';
import { Check } from './history-tab';

vi.mock('@/lib/api', () => ({
  api: vi.fn(),
  apiUrl: (p: string) => `/api/v1${p}`,
  del: vi.fn(),
  upload: vi.fn(),
  ApiError: class extends Error {},
}));
vi.mock('@/auth/auth-context', () => ({
  useAuth: () => ({ can: () => true }),
}));

const fact: Fact = {
  id: 'f1',
  source: 'youth',
  verified: false,
  verified_by: '',
};
const job = (title: string, start: string, current = false): Experience => ({
  ...fact,
  id: title,
  role_title: title,
  employer_name: 'Acme',
  sector_id: null,
  sector: '',
  months: 6,
  employment_type: 'Casual',
  start_date: start,
  end_date: current ? null : `${start.slice(0, 4)}-12-01`,
  is_current: current,
  responsibilities: '',
  achievements: '',
});
const opts = {
  levels: [],
  grades: [],
  skills: [],
  sectors: [],
  work_patterns: [],
  employment_types: [],
  practical_kinds: [],
  language_levels: [],
  languages: [],
  counties: [],
  verification_methods: [],
  verification_statuses: [],
};
const profile = (experience: Experience[]): CvProfileData => ({
  qualifications: [],
  skills: [],
  experience,
  certifications: [],
  practical: [],
  languages: [],
  readiness: {
    ...fact,
    available_from: null,
    work_patterns: [],
    interest_sector_ids: [],
    interest_sectors: [],
    summary: '',
    preferred_roles: [],
    preferred_county_ids: [],
    preferred_counties: [],
    willing_to_relocate: null,
    no_work_experience: false,
  },
  options: opts,
});

function show(experience: Experience[], readOnly: boolean) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <CvEditor
          sections="history"
          paths={cvPaths('p1', false)}
          profile={profile(experience)}
          cv={{} as CvDoc}
          photoVersion={0}
          onChanged={() => {}}
          badge={(f) => <Check f={f} />}
          readOnly={readOnly}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('Education & Experience', () => {
  it('shows a pending check as pending, not as unverified', () => {
    render(
      <Check
        f={{
          ...fact,
          verification: {
            status: 'pending',
            method: '',
            notes: 'Bring the certificate',
            decided_by: '',
            decided_at: null,
          },
        }}
      />,
    );
    expect(screen.getByText('Pending check')).toBeTruthy();
  });

  it('lists work newest first, with the employment type', () => {
    show(
      [job('Old job', '2021-01-01'), job('Now job', '2025-03-01', true)],
      false,
    );
    const titles = screen
      .getAllByText(/job/)
      .map((n) => n.textContent ?? '')
      .filter((t) => t.startsWith('Now') || t.startsWith('Old'));
    expect(titles[0]).toMatch(/^Now job/);
    expect(screen.getAllByText(/Casual/).length).toBeGreaterThan(0);
  });

  it('read-only staff see no add, edit or remove buttons', () => {
    show([job('Old job', '2021-01-01')], true);
    expect(
      screen.queryByRole('button', { name: /Add|Edit|Remove/ }),
    ).toBeNull();
  });

  it('says so when there is no formal work experience', () => {
    show([], true);
    expect(
      screen.getByText('No formal work experience recorded.'),
    ).toBeTruthy();
  });
});
