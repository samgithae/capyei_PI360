import { expect, test, type Page } from '@playwright/test';
import { expectAccessible, signIn } from './support';

/** NEW-052/053/055: a youth's placement history, exit feedback and job-change report.
 * Synthetic seed youth only (portal.youth@example.org). */
async function openPlacement(page: Page) {
  await signIn(page, 'youth');
  await page.goto('/me/placement');
  await expect(
    page.getByRole('heading', { level: 1, name: 'My placement' }),
  ).toBeVisible();
}

test.describe('my placement', () => {
  // Serial: the phone check must see the feedback form before the first test sends it.
  test.describe.configure({ mode: 'serial' });

  test('on a phone it fits the screen and passes the accessibility scan', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await openPlacement(page);
    const wide = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(wide).toBe(false);
    await expectAccessible(page, 'My placement on a phone');
  });

  test('history, exit feedback once, and a job-change report', async ({
    page,
  }) => {
    await openPlacement(page);
    await expect(page.getByText('Still working here')).toBeVisible();
    await expect(page.getByText(/Ended: 2026-05-30/)).toBeVisible();
    await expectAccessible(page, 'My placement');

    await page.getByLabel(/^2 –/).check();
    await page.getByLabel(/Anything you want to tell us/).fill('Late pay');
    await page.getByRole('button', { name: 'Send feedback' }).click();
    await expect(page.getByText(/Your feedback: 2 out of 5/)).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Send feedback' }),
    ).toHaveCount(0);

    await page.getByRole('button', { name: 'I changed jobs' }).click();
    await expect(page.getByRole('status')).toContainText('Thank you');
  });
});
