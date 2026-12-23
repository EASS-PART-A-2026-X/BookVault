import { expect, test } from '@playwright/test';
import { PASSWORD, emailFor, latestEmailTo, logOut, signUp } from './helpers';

test('confirm the email with the emailed link, on another device', async ({ page, browser }) => {
  await signUp(page, 'newcomer');
  const notice = page.getByRole('group', { name: 'Confirm your email' });
  await expect(notice).toContainText(emailFor('newcomer'));

  const email = await latestEmailTo(emailFor('newcomer'), 'Confirm your Book Vault email');
  const link = email.body.match(/http\S+\/confirm-email\?token=[\w-]+/)?.[0] ?? '';
  const phone = await (await browser.newContext()).newPage(); // not logged in
  await phone.goto(link);
  await expect(phone).toHaveURL(/\/confirm-email$/); // token dropped from the address bar
  await phone.getByRole('button', { name: 'Confirm my email' }).click();
  await expect(phone.getByRole('heading', { name: 'Email confirmed' })).toBeVisible();
  await phone.context().close();

  await page.reload();
  await expect(page.getByRole('link', { name: 'Add your first book' })).toBeVisible();
  await expect(notice).toBeHidden();
});

test('statistics count your books', async ({ page }) => {
  await signUp(page, 'counter');
  for (const [title, genre, is_read, rating] of [
    ['Dune', 'Sci-Fi', true, 5],
    ['Foundation', 'Sci-Fi', false, null],
    ['Emma', 'Romance', true, 4],
  ] as const) {
    const data = { title, author: 'Someone', genre, is_read, rating };
    expect((await page.request.post('/api/books', { data })).status()).toBe(201);
  }
  await page.goto('/');
  await page.getByRole('link', { name: 'Your statistics' }).click();
  await expect(page.getByText('67% of your books')).toBeVisible();
  await expect(page.getByText('4.5')).toBeVisible();
  const genres = page.getByRole('table', { name: 'Books by genre' });
  await expect(genres.getByRole('row')).toHaveText([/Genre/, /^Sci-Fi21$/, /^Romance11$/]);

  // 320px: the smallest phone we support, with no sideways scrolling.
  await page.setViewportSize({ width: 320, height: 700 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
  ).toBeLessThanOrEqual(0);
});

test('delete my account: password, are you sure, gone', async ({ page }) => {
  await signUp(page, 'leaving');
  await page.goto('/settings');
  const section = page.getByRole('region', { name: 'Delete my account' });
  await section.getByLabel('Current password').fill(PASSWORD);
  await section.getByRole('button', { name: 'Delete my account' }).click();
  await page.getByRole('button', { name: 'Delete everything' }).click();
  await expect(page.getByText('Your account and your books were deleted.')).toBeVisible();

  await page.getByLabel('Username').fill('leaving');
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('alert')).toContainText('don’t match an account');

  await signUp(page, 'leaving'); // the name and email are free again
  await logOut(page);
});
