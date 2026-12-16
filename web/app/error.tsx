"use client"; // error boundaries must be client components: they catch errors while the page renders

export default function ErrorPage({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <section className="max-w-xl pt-14">
      <h1 className="text-2xl font-bold">The page couldn’t load its data</h1>
      <p className="mt-3 text-pencil">{error.message}</p>
      <p className="mt-3 text-sm text-pencil">
        If the API isn’t running, start it inside WSL with <code className="font-semibold text-ink">python -m job_scout.api</code>, then try again.
      </p>
      <button className="btn-primary mt-6" onClick={reset}>
        Try again
      </button>
    </section>
  );
}
