import { useState } from 'react';
import { useNavigate } from 'react-router';
import { createBook, findDuplicates } from '../api/books';
import { BookForm } from '../components/BookForm';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useSeries } from '../hooks/useSeries';
import { useTropes } from '../hooks/useTropes';
import { EMPTY_FORM, toCreatePayload } from '../lib/bookForm';
import { describeError } from '../lib/errors';
import { useToast } from '../toast/context';
import type { Book, BookCreate } from '../types';

export function AddBookPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const tropes = useTropes();
  const series = useSeries();
  // Set while asking "you already have this one, add it anyway?".
  const [duplicate, setDuplicate] = useState<{ existing: Book; payload: BookCreate } | null>(null);
  const [adding, setAdding] = useState(false);

  async function add(payload: BookCreate) {
    const book = await createBook(payload);
    toast.success(`Added “${book.title}” to your vault.`);
    navigate('/');
  }

  async function addAnyway() {
    if (!duplicate) return;
    setAdding(true);
    try {
      await add(duplicate.payload);
    } catch (error) {
      toast.error(describeError(error).message);
      setAdding(false);
      setDuplicate(null);
    }
  }

  return (
    <section className="narrow" aria-labelledby="add-heading">
      <h1 id="add-heading" className="page-title">
        Add a book
      </h1>
      <div className="card">
        <BookForm
          initialValues={EMPTY_FORM}
          submitLabel="Add book"
          submittingLabel="Adding…"
          onSubmit={async (values) => {
            const payload = toCreatePayload(values);
            const [existing] = await findDuplicates(payload.title, payload.author);
            if (existing) setDuplicate({ existing, payload });
            else await add(payload);
          }}
          onCancel={() => navigate(-1)}
          tropeSuggestions={tropes.map((t) => t.name)}
          seriesSuggestions={series.map((s) => s.name)}
        />
      </div>
      <ConfirmDialog
        open={duplicate !== null}
        title="You already have this book"
        confirmLabel="Add anyway"
        busy={adding}
        onConfirm={addAnyway}
        onCancel={() => setDuplicate(null)}
      >
        <p>
          “{duplicate?.existing.title}” by {duplicate?.existing.author} is already in your vault. Do
          you want to add another copy?
        </p>
      </ConfirmDialog>
    </section>
  );
}
