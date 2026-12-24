import { expect, test } from '@playwright/test';
import { PASSWORD, emailFor, latestEmailTo, logOut, signUp } from './helpers';

test('confirm the email with the emailed button, on another device', async ({ page, browser }) => {
  await signUp(page, 'newcomer');
  const notice = page.getByRole('group', { name: 'Confirm your email' });
  await expect(notice).toContainText(emailFor('newcomer'));

  const email = await latestEmailTo(emailFor('newcomer'), 'Confirm your Book Vault email');
  const inbox = await (await browser.newContext()).newPage(); // not logged in
  await inbox.setContent(email.html);
  const opened = inbox.waitForEvent('popup');
  await inbox.getByRole('link', { name: 'Confirm email' }).click();
  const phone = await opened;
  await expect(phone).toHaveURL(/\/confirm-email$/); // token dropped from the address bar
  await phone.getByRole('button', { name: 'Confirm my email' }).click();
  await expect(phone.getByRole('heading', { name: 'Email confirmed' })).toBeVisible();
  await phone.context().close();

  await page.reload();
  await expect(page.getByRole('link', { name: 'Add your first book' })).toBeVisible();
  await expect(notice).toBeHidden();
});

test('another account on the same computer starts on the home page', async ({ page }) => {
  await signUp(page, 'firstuser');
  await logOut(page);
  await signUp(page, 'seconduser');
  await page.goto('/u/seconduser');
  await expect(page.getByRole('heading', { name: 'seconduser' })).toBeVisible();
  await logOut(page);
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel('Username').fill('firstuser');
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('heading', { name: 'Your books', level: 1 })).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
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

test('profile picture: upload, others see it, remove', async ({ page, browser }) => {
  await signUp(page, 'smiling');
  await page.goto('/profile/edit');
  // A wide photo: blue at the sides, red in the middle.
  const png = await page.evaluate(() => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 3000, height: 1500 });
    const context = canvas.getContext('2d')!;
    context.fillStyle = 'blue';
    context.fillRect(0, 0, 3000, 1500);
    context.fillStyle = 'red';
    context.fillRect(750, 0, 1500, 1500);
    return canvas.toDataURL('image/png').split(',')[1]!;
  });
  await page.getByLabel('Profile picture').setInputFiles({
    name: 'me.png',
    mimeType: 'image/png',
    buffer: Buffer.from(png, 'base64'),
  });
  await expect(page.getByText('Profile picture saved.')).toBeVisible();
  await expect(page.getByRole('banner').locator('img.avatar')).toBeVisible();
  for (const width of [320, 360, 390, 430, 480, 600, 700, 800, 1280]) {
    await page.setViewportSize({ width, height: 720 });
    const extra = () =>
      page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(await extra(), `sideways scroll at ${width}px`).toBeLessThanOrEqual(0);
    // The menu opens inside the screen, and nothing in the header touches its neighbour.
    await page.getByRole('button', { name: 'Menu' }).click();
    const menu = (await page.locator('#header-menu').boundingBox())!;
    expect(menu.x, `menu at ${width}px`).toBeGreaterThanOrEqual(0);
    expect(menu.x + menu.width, `menu at ${width}px`).toBeLessThanOrEqual(width);
    await page.keyboard.press('Escape');
    const gap = await page
      .locator('.brand, .nav-link, .header-menu__button, .user-menu__profile')
      .evaluateAll((items) => {
        const boxes = items.map((item) => item.getBoundingClientRect());
        return Math.min(...boxes.slice(1).map((box, i) => box.left - boxes[i]!.right));
      });
    expect(gap, `space between header buttons at ${width}px`).toBeGreaterThanOrEqual(6);
  }

  // Someone who doesn't follow this private profile still sees the picture.
  const other = await (await browser.newContext()).newPage();
  await signUp(other, 'onlooker');
  await other.goto('/people?q=smiling');
  const seen = other.getByRole('list', { name: 'People' }).locator('img.avatar');
  await expect
    .poll(() =>
      seen.evaluate((img: HTMLImageElement) => {
        const canvas = Object.assign(document.createElement('canvas'), { width: 320, height: 320 });
        const context = canvas.getContext('2d')!;
        context.drawImage(img, 0, 0);
        const [red = 0, , blue = 255] = context.getImageData(8, 160, 1, 1).data;
        return [img.naturalWidth, img.naturalHeight, red > 200 && blue < 60];
      }),
    )
    .toEqual([320, 320, true]); // the middle square, shrunk
  await other.context().close();

  await page.getByRole('button', { name: 'Remove my picture' }).click();
  await expect(page.getByRole('button', { name: 'Add picture' })).toBeVisible();
  await expect(page.locator('img.avatar')).toHaveCount(0);
});

test('change the username: taken, free, and log in with it', async ({ page, browser }) => {
  const other = await (await browser.newContext()).newPage();
  await signUp(other, 'occupied');
  await other.context().close();

  await signUp(page, 'oldname');
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('link', { name: 'Settings' }).click();
  const section = page.getByRole('region', { name: 'Username' });
  await section.getByLabel('Username').fill('Occupied');
  await section.getByLabel('Current password').fill(PASSWORD);
  await section.getByRole('button', { name: 'Save username' }).click();
  await expect(section.getByText('That username is already taken.')).toBeVisible();

  await section.getByLabel('Username').fill('newname');
  await section.getByRole('button', { name: 'Save username' }).click();
  await expect(page.getByText(/You’re @newname now/)).toBeVisible();
  await page.getByRole('banner').getByRole('link', { name: 'newname' }).click();
  await expect(page.getByRole('heading', { name: 'newname' })).toBeVisible();

  await logOut(page);
  await page.getByLabel('Username').fill('newname');
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('heading', { name: 'Your books', level: 1 })).toBeVisible();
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
