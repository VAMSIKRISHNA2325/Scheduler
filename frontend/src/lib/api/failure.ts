import { extractDiagnostics } from "./diagnostics";
import { ApiError } from "./errors";

export interface FailureDescription {
  action: string;
  code: string;
  diagnostics: string[];
  explanation: string;
  requestId?: string;
  retryable: boolean;
  status?: number;
  title: string;
}

export interface FormStatusValue {
  code?: string;
  error: boolean;
  requestId?: string;
  text: string;
}

interface FailureCopy {
  action: string;
  explanation: string;
  retryable: boolean;
  title: string;
}

function copyFor(code: string, subject: string, backendMessage: string): FailureCopy {
  const copies: Record<string, FailureCopy> = {
    NETWORK_REQUEST_FAILED: {
      title: `${subject} could not reach the scheduling service`,
      explanation:
        "The browser could not make a network connection. This can also happen when a browser security policy blocks the request.",
      action:
        "Check your connection and try again. If it continues, share the request ID with an administrator.",
      retryable: true,
    },
    REQUEST_TIMEOUT: {
      title: `${subject} took too long`,
      explanation: "The scheduling service did not respond before the request time limit.",
      action:
        "Try again. For a large schedule, reduce the scope or ask an administrator to check service logs.",
      retryable: true,
    },
    DEPENDENCY_UNAVAILABLE: {
      title: `${subject} is temporarily unavailable`,
      explanation:
        "The scheduling service is running, but a required database or platform dependency is unavailable.",
      action:
        "Wait a moment and retry. If it continues, ask an administrator to check service readiness.",
      retryable: true,
    },
    SESSION_EXPIRED: {
      title: "Your session has ended",
      explanation: "Your secure sign-in session is no longer valid.",
      action: "Sign in again, then repeat the action.",
      retryable: false,
    },
    UNAUTHORIZED: {
      title: "Sign-in is required",
      explanation: "The scheduling service could not verify an active sign-in session.",
      action: "Sign in again, then repeat the action.",
      retryable: false,
    },
    FORBIDDEN: {
      title: `You cannot access ${subject.toLowerCase()}`,
      explanation: "Your factory role does not allow this action.",
      action:
        "Return to an available page or ask a factory administrator to review your membership.",
      retryable: false,
    },
    UNEXPECTED_API_RESPONSE: {
      title: `${subject} returned an unexpected response`,
      explanation: "The response did not match the application contract, so it was not used.",
      action: "Retry once. If it continues, share the request ID with an administrator.",
      retryable: true,
    },
    VALIDATION_ERROR: {
      title: `${subject} needs attention`,
      explanation: "One or more submitted values do not meet the required rules.",
      action: "Review the highlighted values and diagnostic details, then try again.",
      retryable: false,
    },
    SCHEDULE_INPUT_INVALID: {
      title: "The schedule input is not feasible",
      explanation:
        "The selected orders or master data violate one or more scheduling requirements.",
      action:
        "Review the diagnostics, correct the affected routing or resource data, and validate again.",
      retryable: false,
    },
    SCHEDULE_INPUT_NOT_FOUND: {
      title: "Schedule input is no longer available",
      explanation: "An order or resource selected for this schedule could not be found.",
      action: "Refresh the page, review the selected orders, and validate again.",
      retryable: false,
    },
    SCHEDULE_ACTIVE: {
      title: "The schedule is still running",
      explanation: "A schedule cannot be deleted while validation or solving is in progress.",
      action: "Wait for the run to finish, refresh the schedule list, and try again.",
      retryable: true,
    },
    VERSION_CONFLICT: {
      title: `${subject} changed in another session`,
      explanation: "A newer saved version exists, so this older edit was not applied.",
      action: "Reload the latest version, reapply your changes, and save again.",
      retryable: false,
    },
    DUPLICATE_CODE: {
      title: `${subject} already exists`,
      explanation: `A ${subject.toLowerCase()} with this code already exists in the factory.`,
      action: "Use a unique code or edit the existing record.",
      retryable: false,
    },
    ORDER_ALREADY_RELEASED: {
      title: "The order is already released",
      explanation: "Released routing snapshots are immutable and cannot be released a second time.",
      action: "Refresh the order and continue from its released version.",
      retryable: false,
    },
    NO_QUALIFIED_WORKER: {
      title: "No qualified worker is available",
      explanation:
        "No active worker holds every skill this operation requires at the required level.",
      action:
        "Add the missing skill in Master data → Workers, or lower the required level on the routing.",
      retryable: false,
    },
    INVALID_ROUTING: {
      title: "The product routing is incomplete",
      explanation:
        "At least one operation has missing, duplicated, or invalid routing information.",
      action:
        "Review operation order, machine options, skills, and processing times before trying again.",
      retryable: false,
    },
    DOWNLOAD_FAILED: {
      title: `${subject} could not be downloaded`,
      explanation: "The export could not be prepared or transferred to this browser.",
      action:
        "Try the download again. If it continues, share the request ID with an administrator.",
      retryable: true,
    },
    NOT_FOUND: {
      title: `${subject} was not found`,
      explanation: "It may have been removed, or the link may no longer be current.",
      action: "Return to the list and choose an existing record.",
      retryable: false,
    },
    INTERNAL_ERROR: {
      title: `${subject} could not be completed`,
      explanation: "The scheduling service encountered an unexpected internal error.",
      action: "Retry once. If it continues, share the request ID with an administrator.",
      retryable: true,
    },
  };
  return (
    copies[code] ?? {
      title: `${subject} could not be completed`,
      explanation: backendMessage,
      action:
        "Review the details and try again. If it continues, share the request ID with an administrator.",
      retryable: false,
    }
  );
}

export function describeFailure(
  error: unknown,
  context: { subject?: string } = {},
): FailureDescription {
  const subject = context.subject?.trim() || "This request";
  if (!(error instanceof ApiError)) {
    return {
      action: "Try again. If it continues, ask an administrator to review the application logs.",
      code: "UNEXPECTED_ERROR",
      diagnostics: [],
      explanation:
        "The application encountered an unexpected error before it received a usable response.",
      retryable: true,
      title: `${subject} could not be completed`,
    };
  }

  const copy = copyFor(error.code, subject, error.message);
  return {
    ...copy,
    code: error.code,
    diagnostics: extractDiagnostics(error),
    requestId: error.requestId,
    status: error.status,
  };
}

export function toFormStatus(error: unknown, subject: string): FormStatusValue {
  const failure = describeFailure(error, { subject });
  return {
    code: failure.code,
    error: true,
    requestId: failure.requestId,
    text: `${failure.explanation} ${failure.action}`,
  };
}
