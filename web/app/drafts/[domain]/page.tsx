import Link from "next/link";
import { DraftDesk } from "@/components/DraftDesk";
import { ApiError, type Review, serverGet } from "@/lib/api";

// Server component: fetches everything the review screen needs in ONE request, then hands it to the
// client component that holds the editing state. (Data in on the server, interactivity on the client.)
export default async function DraftPage({ params }: { params: Promise<{ domain: string }> }) {
  const { domain } = await params;
  let review: Review;
  try {
    review = await serverGet<Review>(`/api/drafts/${encodeURIComponent(domain)}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 409)) {
      return (
        <section className="max-w-xl pt-14">
          <h1 className="text-2xl font-bold">{domain}</h1>
          <p className="mt-3 text-pencil">{e.message}</p>
          <Link href="/" className="link mt-6 inline-block">
            Back to companies
          </Link>
        </section>
      );
    }
    throw e; // anything else: the error boundary (app/error.tsx)
  }
  return <DraftDesk initial={review} />;
}
