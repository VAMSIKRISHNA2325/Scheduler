import { Clock3 } from "lucide-react";
import Link from "next/link";

export default function AccessPendingPage() {
  return (
    <main className="centered-state" id="main-content">
      <Clock3 aria-hidden="true" />
      <p className="section-index">Access pending</p>
      <h1>Your identity is verified, but no factory is assigned.</h1>
      <p>
        Ask a factory administrator to activate your membership. Passwords and application roles are
        managed separately, so signing in cannot grant factory access by itself.
      </p>
      <Link className="primary-button" href="/login">
        Return to sign in
      </Link>
    </main>
  );
}
