// Shown instantly while a server component waits for the API (the first fit ranking loads an
// embedding model, ~10 s). Next.js wraps the page in <Suspense> with this as the fallback.
export default function Loading() {
  return (
    <section className="pt-14" aria-busy="true">
      <div className="h-10 w-2/3 max-w-xl animate-pulse rounded bg-rule/70" />
      <p className="mt-5 text-pencil">Loading companies and their fit scores…</p>
    </section>
  );
}
