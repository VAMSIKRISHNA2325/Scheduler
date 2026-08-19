import { SearchX } from "lucide-react";
import Link from "next/link";

export default function NotFound() {
  return (
    <main className="centered-state" id="main-content">
      <SearchX aria-hidden="true" />
      <p className="section-index">404 / Not found</p>
      <h1>This planning record does not exist.</h1>
      <p>It may belong to another factory or may no longer be available.</p>
      <Link className="primary-button" href="/dashboard">
        Return to workspace
      </Link>
    </main>
  );
}
