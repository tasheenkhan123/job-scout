// Shown instantly while a server component waits for the API (the first fit ranking loads an
// embedding model, ~10 s). Next.js wraps each page in <Suspense> with this as the fallback.
export default function Loading() {
  return (
    <section className="pt-8" aria-busy="true">
      <div className="h-4 w-40 animate-pulse rounded bg-rule/70" />
      <div className="mt-8 h-10 w-2/3 max-w-xl animate-pulse rounded bg-rule/70" />
      <div className="mt-8 space-y-3">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-16 animate-pulse rounded-xl bg-sheet" />
        ))}
      </div>
      <p className="sr-only">Loading</p>
    </section>
  );
}
