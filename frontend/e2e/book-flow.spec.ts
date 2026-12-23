/**
 * EX2 automated integration flow, against the REAL FastAPI backend on a fresh
 * SQLite database (see playwright.config.ts):
 *   1. open the app (sign up)  5. open it, mark as read, give it 5 stars
 *   2. add a book              6. try an invalid action -> error message shown
 *   3. see it in the list      7. delete it -> confirm it's gone
 *   4. filter by its genre (and by trope)
 * Every step attaches a screenshot to the HTML report.
 */
import { expect, test, type Page } from '@playwright/test';
import { PASSWORD, logOut, signUp } from './helpers';

/** Same-origin API path; requests made with page.request share the login cookie. */
const API = '/api';

const BOOK = {
  title: 'The Left Hand of Darkness',
  author: 'Ursula K. Le Guin',
  genre: 'Fantasy',
  review: 'Winter, loyalty, and a planet without fixed gender.',
  tropes: ['Political Intrigue', 'slow burn'],
};

/** A book in a different genre, so the genre filter has something to hide. */
const OTHER = {
  title: 'Dune',
  author: 'Frank Herbert',
  genre: 'Sci-Fi',
  rating: 4,
  is_read: true,
  tropes: ['chosen one', 'slow burn'],
  book_type: 'standalone',
};

async function snap(page: Page, name: string) {
  await test
    .info()
    .attach(name, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' });
}

function toast(page: Page, text: string | RegExp) {
  return page.getByRole('region', { name: 'Notifications' }).getByText(text);
}

function card(page: Page, title: string) {
  return page
    .getByRole('article')
    .filter({ has: page.getByRole('link', { name: title, exact: true }) });
}

test('add, find, filter, update, reject invalid input and delete a book', async ({ page }) => {
  let bookId = 0;

  await test.step('1. open the app (sign up)', async () => {
    await page.goto('/');
    // Logged out: the app asks you to log in first.
    await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible();
    await page.getByRole('link', { name: 'Create an account' }).click();
    await signUp(page, 'flowreader');
    await expect(page.getByRole('region', { name: 'Your vault is empty' })).toBeVisible();

    // Add one unrelated book through the API (same session cookie), so the genre
    // filter has something to hide; it shows up after a reload.
    const seeded = await page.request.post(`${API}/books`, { data: OTHER });
    expect(seeded.status()).toBe(201);
    await page.reload();
    await expect(page.getByRole('link', { name: OTHER.title, exact: true })).toBeVisible();
    await snap(page, '1-open-app');
  });

  await test.step('2. add a book', async () => {
    await page.getByRole('main').getByRole('link', { name: 'Add book' }).click();
    await expect(page).toHaveURL(/\/books\/new$/);

    await page.getByLabel('Title').fill(BOOK.title);
    await page.getByLabel('Author').fill(BOOK.author);
    await page.getByLabel('Genre').selectOption(BOOK.genre);
    // A series needs a name; stand-alone asks nothing more.
    await page.getByRole('radio', { name: 'Stand-alone' }).check();
    await expect(page.getByLabel('Series name')).toHaveCount(0);
    await page.getByRole('radio', { name: 'Part of a series' }).check();
    await page.getByRole('button', { name: 'Add book' }).click();
    await expect(page.getByText('Series name is required.')).toBeVisible();
    await page.getByLabel('Series name').fill('Hainish Cycle');
    await page.getByLabel(/^Review/).fill(BOOK.review);
    const tropeInput = page.getByLabel(/^Tropes/);
    for (const trope of BOOK.tropes) {
      await tropeInput.fill(trope);
      await tropeInput.press('Enter');
    }
    await expect(page.getByRole('list', { name: 'Chosen tropes' })).toContainText(
      'political intrigue',
    );
    await snap(page, '2a-add-form-filled');

    const created = page.waitForResponse(
      (r) => r.url().endsWith(`${API}/books`) && r.request().method() === 'POST',
    );
    await page.getByRole('button', { name: 'Add book' }).click();
    const response = await created;
    expect(response.status()).toBe(201);
    bookId = (await response.json()).id;

    await expect(toast(page, `Added “${BOOK.title}” to your vault.`)).toBeVisible();
    await snap(page, '2b-added-toast');
  });

  await test.step('3. see it in the list', async () => {
    await expect(page).toHaveURL(/\/$/);
    const ours = card(page, BOOK.title);
    await expect(ours).toBeVisible();
    await expect(ours).toContainText(BOOK.author);
    await expect(ours).toContainText(BOOK.genre);
    await expect(ours).toContainText('Unread');
    await expect(ours).toContainText('Series: Hainish Cycle');
    await expect(card(page, OTHER.title)).toContainText('Stand-alone');
    await expect(ours.getByRole('img', { name: 'Not rated' })).toBeVisible();
    // Tropes were saved normalised (lower case).
    await expect(ours.getByRole('list', { name: 'Tropes' })).toHaveText(/political intrigue/);
    await expect(page.getByText('2 books')).toBeVisible();
    await snap(page, '3-in-list');
  });

  await test.step('4. filter by its genre', async () => {
    await page.getByRole('search').getByLabel('Genre').selectOption(BOOK.genre);
    await expect(page).toHaveURL(/[?&]genre=Fantasy\b/);
    await expect(card(page, BOOK.title)).toBeVisible();
    await expect(page.getByRole('link', { name: OTHER.title, exact: true })).toHaveCount(0);
    await expect(page.getByText('1 book', { exact: true })).toBeVisible();

    // The filter lives in the URL, so it survives a full reload.
    await page.reload();
    await expect(page.getByRole('search').getByLabel('Genre')).toHaveValue(BOOK.genre);
    await expect(card(page, BOOK.title)).toBeVisible();
    await expect(page.getByRole('link', { name: OTHER.title, exact: true })).toHaveCount(0);
    await snap(page, '4a-filtered-by-genre');

    // Search by trope: a shared trope finds both books, a unique one only ours.
    const search = page.getByRole('search');
    await search.getByLabel('Genre').selectOption('');
    await search.getByLabel('Trope').selectOption('slow burn');
    await expect(page).toHaveURL(/[?&]trope=slow\+burn\b/);
    await expect(page.getByText('2 books')).toBeVisible();
    await search.getByLabel('Trope').selectOption('political intrigue');
    await expect(page.getByText('1 book', { exact: true })).toBeVisible();
    await expect(card(page, BOOK.title)).toBeVisible();
    await expect(page.getByRole('link', { name: OTHER.title, exact: true })).toHaveCount(0);
    await snap(page, '4b-filtered-by-trope');

    // Stand-alone books, then one series.
    await search.getByLabel('Trope').selectOption('');
    await search.getByLabel('Series').selectOption('Stand-alone books');
    await expect(card(page, OTHER.title)).toBeVisible();
    await expect(card(page, BOOK.title)).toHaveCount(0);
    await search.getByLabel('Series').selectOption('Hainish Cycle (1)');
    await expect(page).toHaveURL(/[?&]series=Hainish\+Cycle\b/);
    await expect(card(page, BOOK.title)).toBeVisible();
    await expect(card(page, OTHER.title)).toHaveCount(0);
    await snap(page, '4b2-filtered-by-series');
    await search.getByLabel('Series').selectOption('All books');

    // Search by words from the title and the author, then sort.
    await search.getByLabel('Search').fill('dune herbert');
    await expect(page).toHaveURL(/[?&]q=dune\+herbert\b/);
    await expect(page.getByText('1 book', { exact: true })).toBeVisible();
    await expect(card(page, OTHER.title)).toBeVisible();
    await search.getByLabel('Search').fill('');
    const titles = page.getByRole('list', { name: 'Books' }).getByRole('heading');
    await expect(titles).toHaveText([OTHER.title, BOOK.title]); // oldest first
    await search.getByLabel('Sort by').selectOption('Newest added');
    await expect(titles).toHaveText([BOOK.title, OTHER.title]);
    await snap(page, '4c-sorted');
    await search.getByLabel('Sort by').selectOption('Oldest added');

    // Back to the genre filter for the rest of the flow.
    await search.getByLabel('Trope').selectOption('');
    await search.getByLabel('Genre').selectOption(BOOK.genre);
    await expect(page.getByText('1 book', { exact: true })).toBeVisible();
  });

  await test.step('5. open it, mark it as read and give it 5 stars', async () => {
    await page.getByRole('link', { name: BOOK.title, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`/books/${bookId}$`));
    await expect(page.getByRole('heading', { name: BOOK.title, level: 1 })).toBeVisible();

    await page.getByRole('button', { name: 'Mark as read' }).click();
    await expect(toast(page, 'Marked as read.')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Mark as unread' })).toBeVisible();

    await page.getByRole('button', { name: 'Rate 5 out of 5' }).click();
    await expect(toast(page, 'Rated 5 stars.')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Rate 5 out of 5' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    // Saved on the server, not just in the UI.
    const saved = await (await page.request.get(`${API}/books/${bookId}`)).json();
    expect(saved).toMatchObject({ is_read: true, rating: 5 });
    await snap(page, '5-read-and-rated');
  });

  await test.step('6. try an invalid action and see the error message', async () => {
    await page.getByRole('button', { name: 'Edit' }).click();
    const title = page.getByLabel('Title');
    await title.fill('   ');
    await page.getByRole('button', { name: 'Save changes' }).click();

    await expect(page.getByText('Title is required.')).toBeVisible();
    await expect(title).toHaveAttribute('aria-invalid', 'true');
    await expect(title).toBeFocused();
    await snap(page, '6-validation-error');

    // Nothing invalid reached the server.
    const unchanged = await (await page.request.get(`${API}/books/${bookId}`)).json();
    expect(unchanged.title).toBe(BOOK.title);

    await page.getByRole('button', { name: 'Cancel' }).click();
    await expect(page.getByRole('heading', { name: BOOK.title, level: 1 })).toBeVisible();
  });

  await test.step('7. delete the book and confirm it is gone', async () => {
    await page.getByRole('button', { name: 'Delete' }).click();
    const dialog = page.getByRole('alertdialog', { name: 'Delete this book?' });
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText(BOOK.title);
    await snap(page, '7a-confirm-dialog');

    await dialog.getByRole('button', { name: 'Delete' }).click();
    await expect(toast(page, `Deleted “${BOOK.title}”.`)).toBeVisible();

    // Back on the filtered list, where it was the only Fantasy book.
    await expect(page).toHaveURL(/[?&]genre=Fantasy\b/);
    await expect(page.getByRole('region', { name: 'No books match these filters' })).toBeVisible();
    await page.getByRole('main').getByRole('button', { name: 'Clear filters' }).last().click();
    await expect(page.getByRole('link', { name: OTHER.title, exact: true })).toBeVisible();
    await expect(page.getByRole('link', { name: BOOK.title, exact: true })).toHaveCount(0);
    await snap(page, '7b-deleted');

    // Gone on the server, and its page now says so.
    expect((await page.request.get(`${API}/books/${bookId}`)).status()).toBe(404);
    await page.goto(`/books/${bookId}`);
    await expect(page.getByRole('heading', { name: 'Book not found' })).toBeVisible();
    await snap(page, '7c-not-found');
  });
});

test('warns before adding a book you already have', async ({ page }) => {
  await signUp(page, 'twocopies');
  expect((await page.request.post(`${API}/books`, { data: OTHER })).status()).toBe(201);
  await page.goto('/books/new');
  await page.getByLabel('Title').fill('  DUNE ');
  await page.getByLabel('Author').fill('frank herbert');
  await page.getByLabel('Genre').selectOption('Sci-Fi');
  await page.getByRole('radio', { name: 'Stand-alone' }).check();
  await page.getByRole('button', { name: 'Add book' }).click();

  const dialog = page.getByRole('alertdialog', { name: 'You already have this book' });
  await expect(dialog).toContainText('“Dune” by Frank Herbert');
  await snap(page, 'duplicate-warning');
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  expect(await (await page.request.get(`${API}/books`)).json()).toHaveLength(1);

  await page.getByRole('button', { name: 'Add book' }).click();
  await dialog.getByRole('button', { name: 'Add anyway' }).click();
  await expect(page.getByText('2 books')).toBeVisible();
});

test('too many wrong passwords: wait, even with the right one', async ({ page }) => {
  await signUp(page, 'guessed');
  await logOut(page);
  const password = page.getByLabel('Password');
  await page.getByLabel('Username').fill('guessed');
  await password.fill('wrong');
  await page.getByRole('button', { name: 'Show Password' }).click();
  await expect(password).toHaveAttribute('type', 'text');
  for (let i = 0; i < 5; i++) {
    await password.fill('wrong');
    await page.getByRole('button', { name: 'Log in' }).click();
    await expect(password).toHaveValue(''); // cleared after each answer
    await expect(page.getByRole('alert')).toContainText('don’t match an account');
  }
  await password.fill(PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('alert')).toContainText(
    'Too many wrong passwords. Try again in 5 minutes, or reset your password.',
  );
  await snap(page, 'login-locked');
});

test('your own cover: pick a picture, see it everywhere, remove it', async ({ page }) => {
  await signUp(page, 'photographer');
  const created = await page.request.post(`${API}/books`, { data: OTHER });
  const { id } = await created.json();
  await page.goto(`/books/${id}`);
  // A big picture, as from a phone.
  const png = await page.evaluate(() => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 3000, height: 4000 });
    const context = canvas.getContext('2d')!;
    context.fillStyle = 'teal';
    context.fillRect(0, 0, 3000, 4000);
    return canvas.toDataURL('image/png').split(',')[1]!;
  });
  const file = { name: 'photo.png', mimeType: 'image/png', buffer: Buffer.from(png, 'base64') };
  await page.getByLabel('Cover picture').setInputFiles(file);
  await expect(page.getByText('Cover saved.')).toBeVisible();
  const cover = page.locator('img.cover');
  await expect
    .poll(() => cover.evaluate((img: HTMLImageElement) => [img.naturalWidth, img.naturalHeight]))
    .toEqual([480, 640]); // shrunk before it was sent
  await snap(page, 'own-cover');

  await page.goto('/u/photographer');
  await expect(cover).toBeVisible();
  await page.goto(`/books/${id}`);
  await page.getByRole('button', { name: 'Remove my picture' }).click();
  await expect(page.getByRole('button', { name: 'Add cover' })).toBeVisible();
  await expect(cover).toHaveCount(0);

  const notes = { name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') };
  await page.getByLabel('Cover picture').setInputFiles(notes);
  await expect(page.getByText(/can’t be opened as a picture/)).toBeVisible();
});

test('each account only sees its own books', async ({ page }) => {
  let aliceBook = 0;

  await test.step('alice adds a private book', async () => {
    await signUp(page, 'alice');
    const created = await page.request.post(`${API}/books`, {
      data: { title: 'Alice’s Diary', author: 'Alice', genre: 'Non-Fiction' },
    });
    expect(created.status()).toBe(201);
    aliceBook = (await created.json()).id;
    await page.reload();
    await expect(page.getByRole('link', { name: 'Alice’s Diary' })).toBeVisible();
    await logOut(page);
  });

  await test.step('bob cannot see it, not even by its URL', async () => {
    await signUp(page, 'bob');
    await expect(page.getByRole('region', { name: 'Your vault is empty' })).toBeVisible();
    await page.goto(`/books/${aliceBook}`);
    await expect(page.getByRole('heading', { name: 'Book not found' })).toBeVisible();
    expect((await page.request.get(`${API}/books/${aliceBook}`)).status()).toBe(404);
    await snap(page, 'bob-sees-not-found');
    await logOut(page);
  });

  await test.step('logged out: pages redirect to login and come back after', async () => {
    await page.goto(`/books/${aliceBook}`);
    await expect(page).toHaveURL(`/login?next=%2Fbooks%2F${aliceBook}`);
    await page.getByLabel('Username').fill('Alice');
    await page.getByLabel('Password').fill(PASSWORD);
    await page.getByRole('button', { name: 'Log in' }).click();
    await expect(page.getByRole('heading', { name: 'Alice’s Diary', level: 1 })).toBeVisible();
    await snap(page, 'alice-back-in');
  });
});
