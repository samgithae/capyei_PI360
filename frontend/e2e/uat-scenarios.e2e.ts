import { expect, test, type Browser } from '@playwright/test';
import { signIn, USERS } from './support';

/**
 * NEW-067: browser checks for UAT scenarios 1, 2, 7 and 10 (docs/capyei-uat-and-release-notes.md).
 * Synthetic seed only (backend/scripts/seed_dev.py): Person 1x are in Project 1, Person 2x in
 * Project 2, "Shared Sam" is enrolled in both, Person 20 has a submitted assessment.
 */
async function idOf(browser: Browser, name: string): Promise<string> {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await signIn(page, 'admin');
  const r = await page.request.get(
    `/api/v1/participants?search=${encodeURIComponent(name)}`,
  );
  expect(r.ok()).toBe(true);
  const body = await r.json();
  const rows = body.results ?? body.items ?? body;
  const row = rows.find(
    (x: { full_name_source?: string; name?: string }) =>
      (x.full_name_source ?? x.name) === name,
  );
  await ctx.close();
  expect(row, `${name} in the seed`).toBeTruthy();
  return row.id;
}

test.describe('UAT scenarios 1, 2, 7, 10', () => {
  test('1: officer A cannot reach a Project B youth', async ({
    page,
    browser,
  }) => {
    const other = await idOf(browser, 'Person 20');
    await signIn(page, 'po1');
    await page.goto('/youth');
    await expect(page.getByText('Person 10').first()).toBeVisible();
    await expect(page.getByText('Person 20')).toHaveCount(0);
    const r = await page.request.get(`/api/v1/participants/${other}`);
    expect(r.status()).toBe(404);
    await page.goto(`/youth/${other}`);
    await expect(page.getByText('Person 20')).toHaveCount(0);
  });

  test('2: a youth shared by both projects is visible to both officers', async ({
    page,
  }) => {
    for (const who of ['po1', 'po2'] as const) {
      await signIn(page, who);
      await page.goto('/youth');
      await expect(page.getByText('Shared Sam').first()).toBeVisible();
      await page.context().clearCookies();
    }
  });

  test('7: a youth cannot reach another youth’s assessment or record', async ({
    page,
    browser,
  }) => {
    const other = await idOf(browser, 'Person 20');
    await signIn(page, 'youth');
    for (const url of [
      `/api/v1/participants/${other}/assessments`,
      `/api/v1/participants/${other}`,
    ]) {
      const r = await page.request.get(url);
      expect([403, 404]).toContain(r.status());
    }
    await page.goto('/');
    await expect(page.getByText(/competency/i)).toHaveCount(0);
  });

  test('10: a project officer has no export of other projects’ records', async ({
    page,
  }) => {
    await signIn(page, 'po1');
    await page.goto('/youth');
    // Identifiable export is a grant to a named person, not part of the role (C-2, D-085).
    await expect(page.getByRole('button', { name: 'Export' })).toHaveCount(0);
    const r = await page.request.post('/api/v1/exports/table/youth', {
      data: { format: 'csv', purpose: 'UAT check' },
    });
    expect([401, 403]).toContain(r.status());
    expect(USERS.po1.username).toBe('dev.po1');
  });
});
