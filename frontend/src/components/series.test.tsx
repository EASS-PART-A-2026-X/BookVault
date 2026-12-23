/** Stand-alone or part of a series: the form, the labels and the filter. */
import { screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { makeBook } from '../test/fixtures';
import { mocked, resetApiMocks, serverValidationError } from '../test/mockApi';
import { renderApp } from '../test/render';

vi.mock('../api/books', async () => (await import('../test/mockApiFactory')).default());

beforeEach(() => {
  resetApiMocks();
  mocked.listBooks.mockResolvedValue([]);
  mocked.listSeries.mockResolvedValue([
    { name: 'Dune', book_count: 2 },
    { name: 'האמפיריאן', book_count: 1 },
  ]);
});

type User = Awaited<ReturnType<typeof renderApp>>['user'];
const standalone = () => screen.getByRole('radio', { name: 'Stand-alone' });
const partOfSeries = () => screen.getByRole('radio', { name: 'Part of a series' });

async function fillRest(user: User) {
  await user.type(screen.getByLabelText('Title'), 'Dune Messiah');
  await user.type(screen.getByLabelText('Author'), 'Frank Herbert');
  await user.selectOptions(screen.getByLabelText('Genre'), 'Sci-Fi');
}
const submit = (user: User) => user.click(screen.getByRole('button', { name: 'Add book' }));

describe('series on the form', () => {
  it('needs a choice, and asks for a name only for a series', async () => {
    const { user } = await renderApp('/books/new');
    await fillRest(user);
    expect(screen.queryByLabelText('Series name')).not.toBeInTheDocument();
    await submit(user);
    expect(screen.getByText('Choose stand-alone or part of a series.')).toBeInTheDocument();
    expect(standalone()).toHaveFocus();

    await user.click(partOfSeries());
    expect(screen.queryByText('Choose stand-alone or part of a series.')).not.toBeInTheDocument();
    await user.type(screen.getByLabelText('Series name'), '   ');
    await submit(user);
    expect(screen.getByText('Series name is required.')).toBeInTheDocument();
    expect(screen.getByLabelText('Series name')).toHaveFocus();
    expect(mocked.createBook).not.toHaveBeenCalled();
  });

  it('sends the series name, trimmed', async () => {
    mocked.createBook.mockResolvedValue(makeBook());
    const { user } = await renderApp('/books/new');
    await fillRest(user);
    await user.click(partOfSeries());
    await user.type(screen.getByLabelText('Series name'), '  Dune  Saga ');
    await submit(user);
    await waitFor(() =>
      expect(mocked.createBook).toHaveBeenCalledWith(
        expect.objectContaining({ book_type: 'series', series_name: 'Dune Saga' }),
      ),
    );
  });

  it('stand-alone opens nothing and drops a name typed before', async () => {
    mocked.createBook.mockResolvedValue(makeBook());
    const { user } = await renderApp('/books/new');
    await fillRest(user);
    await user.click(partOfSeries());
    await user.type(screen.getByLabelText('Series name'), 'Dune');
    await user.click(standalone());
    expect(screen.queryByLabelText('Series name')).not.toBeInTheDocument();
    await submit(user);
    await waitFor(() =>
      expect(mocked.createBook).toHaveBeenCalledWith(
        expect.objectContaining({ book_type: 'standalone', series_name: null }),
      ),
    );
  });

  it('shows a server 422 next to the series name', async () => {
    mocked.createBook.mockRejectedValue(
      serverValidationError([
        { type: 'value_error', loc: ['body', 'series_name'], msg: 'Value error, Bad series' },
      ]),
    );
    const { user } = await renderApp('/books/new');
    await fillRest(user);
    await user.click(partOfSeries());
    await user.type(screen.getByLabelText('Series name'), 'Dune');
    await submit(user);
    await waitFor(() =>
      expect(screen.getByLabelText('Series name')).toHaveAttribute('aria-invalid', 'true'),
    );
  });

  it('fills in the choice when editing', async () => {
    mocked.getBook.mockResolvedValue(makeBook({ id: 4, book_type: 'series', series_name: 'Dune' }));
    const { user } = await renderApp('/books/4');
    await user.click(await screen.findByRole('button', { name: 'Edit' }));
    expect(partOfSeries()).toBeChecked();
    expect(screen.getByLabelText('Series name')).toHaveValue('Dune');
  });
});

describe('series on a book', () => {
  it('is shown on the cards, and left out when never chosen', async () => {
    mocked.listBooks.mockResolvedValue([
      makeBook({ title: 'One', book_type: 'series', series_name: 'Dune' }),
      makeBook({ title: 'Two' }),
      makeBook({ title: 'Three', book_type: null }),
    ]);
    await renderApp('/');
    const card = async (name: string) =>
      (await screen.findByRole('link', { name })).closest('article')!;
    expect(await card('One')).toHaveTextContent('Series: Dune');
    expect(await card('Two')).toHaveTextContent('Stand-alone');
    expect(await card('Three')).not.toHaveTextContent(/Stand-alone|Series/);
  });

  it('links to the rest of the series from the book page', async () => {
    mocked.getBook.mockResolvedValue(
      makeBook({ id: 5, book_type: 'series', series_name: 'A & B' }),
    );
    await renderApp('/books/5');
    expect(await screen.findByRole('link', { name: 'A & B' })).toHaveAttribute(
      'href',
      '/?series=A%20%26%20B',
    );
  });
});

describe('series filter', () => {
  const lastFilters = () => mocked.listBooks.mock.calls.at(-1)?.[0];

  it('filters by stand-alone, by any series and by one series', async () => {
    const { user } = await renderApp('/');
    const select = screen.getByLabelText('Series');
    await within(select).findByRole('option', { name: 'Dune (2)' });

    await user.selectOptions(select, 'Stand-alone books');
    await waitFor(() => expect(lastFilters()).toEqual({ book_type: 'standalone' }));
    expect(screen.getByTestId('location')).toHaveTextContent('/?type=standalone');

    await user.selectOptions(select, 'All series');
    await waitFor(() => expect(lastFilters()).toEqual({ book_type: 'series' }));

    await user.selectOptions(select, 'האמפיריאן (1)');
    await waitFor(() => expect(lastFilters()).toEqual({ series: 'האמפיריאן' }));

    await user.selectOptions(select, 'All books');
    await waitFor(() => expect(lastFilters()).toEqual({}));
  });

  it('applies a series from the URL, whatever its capitals', async () => {
    await renderApp('/?series=dune');
    await waitFor(() => expect(lastFilters()).toEqual({ series: 'dune' }));
    const select = screen.getByLabelText<HTMLSelectElement>('Series');
    await waitFor(() => expect(select.selectedOptions[0]).toHaveTextContent('Dune (2)'));
  });
});
