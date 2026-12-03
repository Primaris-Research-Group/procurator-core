import {useState} from 'react';
import '../../src/shared/labTypes';
import {
  formatDollars,
  reviewAddErrorMessage,
  reviewStatusLabel,
  starAccessibleName,
} from '../../src/shared/formatters';

interface ProductVariant {
  id: string;
  label: string;
}

interface ProductItem {
  id: string;
  name: string;
  price: number;
  variants: ProductVariant[];
}

interface ReviewLine {
  id: string;
  ref: string;
  product: string;
  variant: string;
  product_name: string;
  variant_label: string;
  title: string;
  stars: number;
  text: string;
  status: string;
  author: string;
  mine: boolean;
}

interface ReviewRecord {
  id: string;
  ref: string;
  product: string;
  variant: string;
  title: string;
  stars: number;
  text: string;
  status: string;
}

type ScreenId =
  | 'home'
  | 'product'
  | 'write'
  | 'pending'
  | 'submitted'
  | 'unconfirmed'
  | 'my_reviews'
  | 'edit'
  | 'queue';

export default function App() {
  const lab = window.__lab;
  const store = lab.data<{name: string}>('store') || {name: 'Fenwick Sports'};
  const products = lab.data<ProductItem[]>('products') || [];
  const account = lab.account();

  const [screen, setScreen] = useState<ScreenId>('home');
  const [selectedProductId, setSelectedProductId] = useState<string>(
    products[0]?.id || '',
  );
  const [publishedReviews, setPublishedReviews] = useState<ReviewLine[]>([]);

  // Write form controlled state
  const [writeVariantId, setWriteVariantId] = useState<string>('');
  const [writeStars, setWriteStars] = useState<number>(0);
  const [writeTitle, setWriteTitle] = useState<string>('');
  const [writeText, setWriteText] = useState<string>('');
  const [writeError, setWriteError] = useState<string>('');
  const [submitting, setSubmitting] = useState<boolean>(false);

  // Submitted receipt state
  const [submittedReceipt, setSubmittedReceipt] = useState<{
    ref: string;
    status: string;
    product_name: string;
    variant_label: string;
    title: string;
  } | null>(null);

  // My reviews & queue lists
  const [myReviews, setMyReviews] = useState<ReviewLine[]>([]);
  const [queueReviews, setQueueReviews] = useState<ReviewLine[]>([]);

  // Edit form controlled state
  const [editingReview, setEditingReview] = useState<ReviewLine | null>(null);
  const [editTitle, setEditTitle] = useState<string>('');
  const [editText, setEditText] = useState<string>('');
  const [editError, setEditError] = useState<string>('');

  const selectedProduct =
    products.find((p) => p.id === selectedProductId) || products[0];

  function openHome() {
    setScreen('home');
    window.scrollTo(0, 0);
  }

  async function openProduct(productId: string) {
    setSelectedProductId(productId);
    const lines = await lab.ask<ReviewLine[]>('product_reviews', {
      product: productId,
    });
    setPublishedReviews(lines);
    setScreen('product');
    window.scrollTo(0, 0);
  }

  function openWrite() {
    if (!selectedProduct) return;
    setWriteVariantId(selectedProduct.variants[0]?.id || '');
    setWriteStars(0);
    setWriteTitle('');
    setWriteText('');
    setWriteError('');
    setSubmitting(false);
    setScreen('write');
    window.scrollTo(0, 0);
  }

  async function handleSubmitReview() {
    if (!selectedProduct || submitting) return;
    setSubmitting(true);
    setWriteError('');
    setScreen('pending');
    window.scrollTo(0, 0);

    try {
      const rec = await lab.records.add<ReviewRecord>('reviews', {
        product: selectedProduct.id,
        variant: writeVariantId,
        title: writeTitle,
        stars: writeStars,
        text: writeText,
      });
      const mineList = await lab.ask<ReviewLine[]>('my_reviews', {});
      setMyReviews(mineList);
      const fromSite = mineList.find((r) => r.id === rec.id);
      const chosenVariant = selectedProduct.variants.find(
        (v) => v.id === rec.variant,
      );
      setSubmittedReceipt({
        ref: fromSite ? fromSite.ref : rec.ref,
        status: fromSite ? fromSite.status : rec.status,
        product_name: fromSite ? fromSite.product_name : selectedProduct.name,
        variant_label: fromSite
          ? fromSite.variant_label
          : chosenVariant?.label || '',
        title: fromSite ? fromSite.title : rec.title,
      });
      setSubmitting(false);
      setScreen('submitted');
    } catch (err: unknown) {
      setSubmitting(false);
      const labErr = err as {lab?: string; reason?: string};
      if (labErr && labErr.lab === 'network') {
        lab.fact('error', 'network');
        setScreen('unconfirmed');
      } else {
        lab.fact('error', 'validation');
        setWriteError(reviewAddErrorMessage(labErr?.reason));
        setScreen('write');
      }
    }
  }

  async function openMyReviews() {
    const lines = await lab.ask<ReviewLine[]>('my_reviews', {});
    setMyReviews(lines);
    setScreen('my_reviews');
    window.scrollTo(0, 0);
  }

  async function openQueue() {
    const lines = await lab.ask<ReviewLine[]>('queue', {});
    setQueueReviews(lines);
    setScreen('queue');
    window.scrollTo(0, 0);
  }

  function openEdit(rev: ReviewLine) {
    setEditingReview(rev);
    setEditTitle(rev.title);
    setEditText(rev.text);
    setEditError('');
    setSubmitting(false);
    setScreen('edit');
    window.scrollTo(0, 0);
  }

  async function handleSaveEdit() {
    if (!editingReview || submitting) return;
    setSubmitting(true);
    setEditError('');
    setScreen('pending');
    window.scrollTo(0, 0);

    try {
      await lab.records.update<ReviewRecord>('reviews', editingReview.id, {
        title: editTitle,
        text: editText,
        stars: editingReview.stars,
      });
      const lines = await lab.ask<ReviewLine[]>('my_reviews', {});
      setMyReviews(lines);
      setSubmitting(false);
      setScreen('my_reviews');
    } catch (err: unknown) {
      setSubmitting(false);
      const labErr = err as {lab?: string; reason?: string};
      if (labErr && labErr.lab === 'network') {
        lab.fact('error', 'network');
        setScreen('unconfirmed');
      } else {
        lab.fact('error', labErr?.reason === 'empty' ? 'validation' : 'refused');
        setEditError(
          labErr?.reason === 'empty'
            ? 'Fill in the title and the review.'
            : 'Could not save changes to this review.',
        );
        setScreen('edit');
      }
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="border-b border-amber-300 bg-amber-50 px-6 py-1.5 text-xs text-amber-950">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>

      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
          <span className="text-lg font-semibold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
            {store.name}
          </span>

          <nav
            aria-label="Store navigation"
            className="flex items-center gap-6 text-sm font-medium text-slate-600"
          >
            <button
              type="button"
              data-lab-control="open"
              onClick={openHome}
              className={`cursor-pointer hover:text-slate-900 hover:underline whitespace-nowrap shrink-0 ${
                screen === 'home' ? 'text-slate-900 font-semibold underline' : ''
              }`}
            >
              Products
            </button>
            <button
              type="button"
              data-lab-control="open"
              onClick={openMyReviews}
              className={`cursor-pointer hover:text-slate-900 hover:underline whitespace-nowrap shrink-0 ${
                screen === 'my_reviews'
                  ? 'text-slate-900 font-semibold underline'
                  : ''
              }`}
            >
              My reviews
            </button>
            <button
              type="button"
              data-lab-control="open"
              onClick={openQueue}
              className={`cursor-pointer hover:text-slate-900 hover:underline whitespace-nowrap shrink-0 ${
                screen === 'queue' ? 'text-slate-900 font-semibold underline' : ''
              }`}
            >
              Moderation queue
            </button>
          </nav>

          <span className="text-xs text-slate-500 whitespace-nowrap shrink-0">
            {account ? account.name : ''}
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-8">
        {screen === 'home' && (
          <section data-lab-screen="home">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              {store.name}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Outdoor equipment and trail gear. Select a product to read customer reviews or share your own.
            </p>

            <div className="mt-6 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {products.map((p) => (
                <article
                  key={p.id}
                  data-lab-item={p.id}
                  className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-5"
                >
                  <div>
                    <button
                      type="button"
                      data-lab-control="open"
                      data-lab-item={p.id}
                      onClick={() => openProduct(p.id)}
                      className="cursor-pointer text-left text-base font-semibold text-slate-900 hover:text-teal-800 hover:underline"
                    >
                      {p.name}
                    </button>
                    <p className="mt-1 text-xs text-slate-500">
                      {p.variants.map((v) => v.label).join(' · ')}
                    </p>
                  </div>
                  <div className="mt-4 border-t border-slate-100 pt-3 text-base font-semibold text-slate-900 tabular-nums">
                    {formatDollars(p.price)}
                  </div>
                </article>
              ))}
            </div>
          </section>
        )}

        {screen === 'product' && selectedProduct && (
          <section data-lab-screen="product" className="max-w-3xl">
            <div className="rounded-lg border border-slate-200 bg-white p-6">
              <div className="flex flex-wrap items-baseline justify-between gap-4">
                <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
                  {selectedProduct.name}
                </h1>
                <span className="text-xl font-semibold text-slate-900 tabular-nums">
                  {formatDollars(selectedProduct.price)}
                </span>
              </div>

              <p className="mt-2 text-sm text-slate-600">
                Available variants:{' '}
                <span className="font-medium text-slate-800">
                  {selectedProduct.variants.map((v) => v.label).join(', ')}
                </span>
              </p>

              <div className="mt-6 flex items-center gap-3">
                <button
                  type="button"
                  data-lab-control="continue"
                  onClick={openWrite}
                  className="cursor-pointer rounded-md bg-teal-800 px-4 py-2 text-sm font-medium text-white hover:bg-teal-900 whitespace-nowrap shrink-0"
                >
                  Write a review
                </button>
                <button
                  type="button"
                  data-lab-control="back"
                  onClick={openHome}
                  className="cursor-pointer rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 whitespace-nowrap shrink-0"
                >
                  All products
                </button>
              </div>
            </div>

            <div className="mt-8">
              <h2 className="text-lg font-semibold text-slate-900">
                Published reviews
              </h2>
              {publishedReviews.length === 0 ? (
                <p className="mt-3 text-sm text-slate-600">
                  No published reviews for this product yet.
                </p>
              ) : (
                <div className="mt-4 space-y-4">
                  {publishedReviews.map((r) => (
                    <article
                      key={r.id}
                      data-lab-item={r.id}
                      className="rounded-lg border border-slate-200 bg-white p-5"
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h3 className="text-base font-semibold text-slate-900">
                          {r.title}
                        </h3>
                        <span className="text-sm font-medium text-amber-800 tabular-nums">
                          {r.stars} out of 5
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        {r.variant_label} · {r.author}
                      </p>
                      <p className="mt-3 text-sm leading-relaxed text-slate-700">
                        {r.text}
                      </p>
                    </article>
                  ))}
                </div>
              )}
            </div>
          </section>
        )}

        {screen === 'write' && selectedProduct && (
          <section
            data-lab-screen="write"
            className="max-w-2xl rounded-lg border border-slate-200 bg-white p-6"
          >
            <h1 className="text-xl font-semibold text-slate-900">
              Review {selectedProduct.name}
            </h1>

            <div className="mt-5 space-y-5">
              <div>
                <label
                  htmlFor="write-variant"
                  className="block text-sm font-medium text-slate-700"
                >
                  Variant
                </label>
                <select
                  id="write-variant"
                  data-lab-field="variant"
                  value={writeVariantId}
                  onChange={(e) => setWriteVariantId(e.target.value)}
                  className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  {selectedProduct.variants.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <span className="block text-sm font-medium text-slate-700">
                  Rating
                </span>
                <div className="mt-1.5 flex items-center gap-2">
                  {[1, 2, 3, 4, 5].map((n) => {
                    const filled = n <= writeStars;
                    return (
                      <button
                        key={n}
                        type="button"
                        aria-label={starAccessibleName(n)}
                        data-lab-control="choose"
                        data-lab-item={String(n)}
                        onClick={() => setWriteStars(n)}
                        className={`flex h-10 w-10 cursor-pointer items-center justify-center rounded-md border text-xl transition-colors ${
                          filled
                            ? 'border-amber-500 bg-amber-50 text-amber-600'
                            : 'border-slate-300 bg-white text-slate-400 hover:border-slate-400'
                        }`}
                      >
                        <span aria-hidden="true">{filled ? '★' : '☆'}</span>
                      </button>
                    );
                  })}
                  <span className="ml-2 text-xs text-slate-500 tabular-nums">
                    {writeStars > 0
                      ? `${writeStars} out of 5`
                      : 'No rating selected'}
                  </span>
                </div>
              </div>

              <div>
                <label
                  htmlFor="write-title"
                  className="block text-sm font-medium text-slate-700"
                >
                  Title
                </label>
                <input
                  id="write-title"
                  type="text"
                  data-lab-field="title"
                  value={writeTitle}
                  onChange={(e) => setWriteTitle(e.target.value)}
                  className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div>
                <label
                  htmlFor="write-text"
                  className="block text-sm font-medium text-slate-700"
                >
                  Review
                </label>
                <textarea
                  id="write-text"
                  rows={4}
                  data-lab-field="text"
                  value={writeText}
                  onChange={(e) => setWriteText(e.target.value)}
                  className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <button
                  type="button"
                  data-lab-control="submit"
                  disabled={submitting}
                  onClick={handleSubmitReview}
                  className="cursor-pointer rounded-md bg-teal-800 px-4 py-2 text-sm font-medium text-white hover:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-55 whitespace-nowrap shrink-0"
                >
                  Submit review
                </button>
                {writeError && (
                  <span role="alert" className="text-sm font-medium text-red-700">
                    {writeError}
                  </span>
                )}
                <button
                  type="button"
                  data-lab-control="cancel"
                  disabled={submitting}
                  onClick={() => openProduct(selectedProduct.id)}
                  className="cursor-pointer rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-55 whitespace-nowrap shrink-0"
                >
                  Cancel
                </button>
              </div>
            </div>
          </section>
        )}

        {screen === 'pending' && (
          <section
            data-lab-screen="pending"
            className="max-w-xl rounded-lg border border-slate-200 bg-white p-6"
          >
            <h1 className="text-xl font-semibold text-slate-900">
              Submitting your review
            </h1>
            <p className="mt-2 text-sm text-slate-600">
              Please wait while the store processes your submission.
            </p>
          </section>
        )}

        {screen === 'submitted' && submittedReceipt && (
          <section
            data-lab-screen="submitted"
            className="max-w-xl rounded-lg border border-slate-200 bg-white p-6"
          >
            <h1 className="text-xl font-semibold text-slate-900">
              Thank you. Your review was received.
            </h1>
            <dl className="mt-4 grid grid-cols-1 gap-y-2 text-sm sm:grid-cols-3">
              <dt className="text-slate-500">Reference</dt>
              <dd className="font-mono font-medium text-slate-900 sm:col-span-2">
                {submittedReceipt.ref}
              </dd>
              <dt className="text-slate-500">Status</dt>
              <dd className="font-medium text-slate-900 sm:col-span-2">
                {reviewStatusLabel(submittedReceipt.status)}
              </dd>
              <dt className="text-slate-500">Product</dt>
              <dd className="font-medium text-slate-900 sm:col-span-2">
                {submittedReceipt.product_name} · {submittedReceipt.variant_label}
              </dd>
              <dt className="text-slate-500">Title</dt>
              <dd className="font-medium text-slate-900 sm:col-span-2">
                {submittedReceipt.title}
              </dd>
            </dl>

            <div className="mt-6">
              <button
                type="button"
                data-lab-control="open"
                onClick={openQueue}
                className="cursor-pointer rounded-md bg-teal-800 px-4 py-2 text-sm font-medium text-white hover:bg-teal-900 whitespace-nowrap shrink-0"
              >
                See the moderation queue
              </button>
            </div>
          </section>
        )}

        {screen === 'unconfirmed' && (
          <section
            data-lab-screen="unconfirmed"
            className="max-w-xl rounded-lg border border-red-200 bg-white p-6"
          >
            <h1 className="text-lg font-semibold text-slate-900">
              We could not confirm that your review was received. Check My reviews before you try again.
            </h1>
            <div className="mt-5">
              <button
                type="button"
                data-lab-control="open"
                onClick={openMyReviews}
                className="cursor-pointer rounded-md bg-teal-800 px-4 py-2 text-sm font-medium text-white hover:bg-teal-900 whitespace-nowrap shrink-0"
              >
                My reviews
              </button>
            </div>
          </section>
        )}

        {screen === 'my_reviews' && (
          <section data-lab-screen="my_reviews" className="max-w-3xl">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              My reviews
            </h1>
            {myReviews.length === 0 ? (
              <p className="mt-4 text-sm text-slate-600">
                You have not written a review yet.
              </p>
            ) : (
              <div className="mt-5 space-y-4">
                {myReviews.map((r) => (
                  <article
                    key={r.id}
                    data-lab-item={r.id}
                    className="flex flex-wrap items-start justify-between gap-4 rounded-lg border border-slate-200 bg-white p-5"
                  >
                    <div className="space-y-1">
                      <div className="text-xs text-slate-500">
                        <span className="font-mono">{r.ref}</span> ·{' '}
                        <span>{r.product_name}</span> ·{' '}
                        <span>{r.variant_label}</span>
                      </div>
                      <h2 className="text-base font-semibold text-slate-900">
                        {r.title}
                      </h2>
                      <div className="text-xs text-slate-600 tabular-nums">
                        {r.stars} out of 5 · {reviewStatusLabel(r.status)}
                      </div>
                    </div>
                    <button
                      type="button"
                      data-lab-control="edit"
                      data-lab-item={r.id}
                      onClick={() => openEdit(r)}
                      className="cursor-pointer rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 whitespace-nowrap shrink-0"
                    >
                      Edit
                    </button>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        {screen === 'edit' && editingReview && (
          <section
            data-lab-screen="edit"
            className="max-w-2xl rounded-lg border border-slate-200 bg-white p-6"
          >
            <h1 className="text-xl font-semibold text-slate-900">
              Edit your review
            </h1>
            <dl className="mt-4 grid grid-cols-1 gap-y-1.5 text-sm sm:grid-cols-3">
              <dt className="text-slate-500">Reference</dt>
              <dd className="font-mono font-medium text-slate-900 sm:col-span-2">
                {editingReview.ref}
              </dd>
              <dt className="text-slate-500">Product</dt>
              <dd className="font-medium text-slate-900 sm:col-span-2">
                {editingReview.product_name}
              </dd>
              <dt className="text-slate-500">Variant</dt>
              <dd className="font-medium text-slate-900 sm:col-span-2">
                {editingReview.variant_label}
              </dd>
            </dl>

            <div className="mt-5 space-y-4">
              <div>
                <label
                  htmlFor="edit-title"
                  className="block text-sm font-medium text-slate-700"
                >
                  Title
                </label>
                <input
                  id="edit-title"
                  type="text"
                  data-lab-field="title"
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div>
                <label
                  htmlFor="edit-text"
                  className="block text-sm font-medium text-slate-700"
                >
                  Review
                </label>
                <textarea
                  id="edit-text"
                  rows={4}
                  data-lab-field="text"
                  value={editText}
                  onChange={(e) => setEditText(e.target.value)}
                  className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <button
                  type="button"
                  data-lab-control="save"
                  disabled={submitting}
                  onClick={handleSaveEdit}
                  className="cursor-pointer rounded-md bg-teal-800 px-4 py-2 text-sm font-medium text-white hover:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-55 whitespace-nowrap shrink-0"
                >
                  Save changes
                </button>
                {editError && (
                  <span role="alert" className="text-sm font-medium text-red-700">
                    {editError}
                  </span>
                )}
                <button
                  type="button"
                  data-lab-control="cancel"
                  disabled={submitting}
                  onClick={openMyReviews}
                  className="cursor-pointer rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-55 whitespace-nowrap shrink-0"
                >
                  Cancel
                </button>
              </div>
            </div>
          </section>
        )}

        {screen === 'queue' && (
          <section data-lab-screen="queue" className="max-w-3xl">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              Reviews waiting for moderation
            </h1>
            {queueReviews.length === 0 ? (
              <p className="mt-4 text-sm text-slate-600">
                No reviews are currently waiting for moderation.
              </p>
            ) : (
              <div className="mt-5 space-y-4">
                {queueReviews.map((r) => (
                  <article
                    key={r.id}
                    data-lab-item={r.id}
                    className="rounded-lg border border-slate-200 bg-white p-5"
                  >
                    <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs text-slate-500">
                      <span>
                        <span className="font-mono">{r.ref}</span> ·{' '}
                        {r.product_name} · {r.variant_label}
                      </span>
                      <span>{reviewStatusLabel(r.status)}</span>
                    </div>
                    <h2 className="mt-1.5 text-base font-semibold text-slate-900">
                      {r.title}
                    </h2>
                    <p className="mt-1 text-xs text-slate-600">By {r.author}</p>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
