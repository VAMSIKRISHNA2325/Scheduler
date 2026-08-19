import { notFound, unstable_rethrow } from "next/navigation";

import { ApiError } from "./api/errors";
import { describeFailure, type FailureDescription } from "./api/failure";

export async function loadPageData<T>(
  load: () => Promise<T>,
  options: { notFoundOn404?: boolean; subject?: string } = {},
): Promise<{ data: T; ok: true } | { failure: FailureDescription; ok: false }> {
  try {
    return { data: await load(), ok: true };
  } catch (error) {
    unstable_rethrow(error);
    if (options.notFoundOn404 && error instanceof ApiError && error.status === 404) notFound();
    return { failure: describeFailure(error, { subject: options.subject }), ok: false };
  }
}
