/** Every error this package throws. `message` is written for the person running the check. */
export class CheckerError extends Error {
  readonly code: string;

  constructor(code: string, message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = "CheckerError";
    this.code = code;
  }
}

export type LimitCode =
  | "not_a_folder"
  | "no_manifest"
  | "several_resources"
  | "too_many_entries"
  | "no_files"
  | "too_many_files"
  | "too_large"
  | "file_too_large"
  | "body_too_large"
  | "not_checked_type"
  | "secret";

/** Refused before anything was sent: what was asked for is outside the checker's limits. */
export class CheckerLimitError extends CheckerError {
  declare readonly code: LimitCode;

  constructor(code: LimitCode, message: string) {
    super(code, message);
    this.name = "CheckerLimitError";
  }
}

/** HTTP 429 (too many checks from this address) or 503 "busy". */
export class CheckerRateLimitError extends CheckerError {
  declare readonly code: "rate_limited" | "busy";
  readonly status: number;
  /** Seconds until a check is accepted again, when the server said. */
  readonly retryAfterSeconds: number | null;

  constructor(code: "rate_limited" | "busy", status: number, message: string, retryAfterSeconds: number | null) {
    super(code, message);
    this.name = "CheckerRateLimitError";
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

/** Any other answer that was not a result: the API's own code and message when it sent them. */
export class CheckerApiError extends CheckerError {
  readonly status: number;

  constructor(status: number, code: string, message: string) {
    super(code, message);
    this.name = "CheckerApiError";
    this.status = status;
  }
}

/** The API could not be reached, did not answer in time, or the request was cancelled. */
export class CheckerNetworkError extends CheckerError {
  declare readonly code: "network" | "timeout" | "aborted";

  constructor(code: "network" | "timeout" | "aborted", message: string, options?: { cause?: unknown }) {
    super(code, message, options);
    this.name = "CheckerNetworkError";
  }
}
