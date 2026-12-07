"""Domain exceptions shared by services, views and API endpoints.

Keeping HTTP status mapping here means views can translate a single exception family
into consistent responses without knowing the business rules.
"""


class DomainError(Exception):
    """Base class for expected, user-facing business-rule failures."""

    http_status = 400
    code = "domain_error"
    default_message = "The request could not be completed."

    def __init__(self, message=None, *, code=None, details=None):
        self.message = message or self.default_message
        self.code = code or self.code
        self.details = details or {}
        super().__init__(self.message)


class AuthenticationRequiredError(DomainError):
    http_status = 401
    code = "authentication_required"
    default_message = "Please log in to continue."


class PermissionDeniedError(DomainError):
    http_status = 403
    code = "permission_denied"
    default_message = "Your role does not allow that action."


class UnapprovedVolunteerError(PermissionDeniedError):
    code = "unapproved_volunteer"
    default_message = "Your volunteer account is not approved yet."


class NotFoundError(DomainError):
    http_status = 404
    code = "not_found"
    default_message = "The requested record was not found."


class DomainValidationError(DomainError):
    http_status = 400
    code = "validation_error"
    default_message = "Please correct the submitted values."


class ShiftNotOpenError(DomainValidationError):
    code = "shift_not_open"
    default_message = "That shift is not open for signups."


class ConflictError(DomainError):
    http_status = 409
    code = "conflict"
    default_message = "That action conflicts with the current state."


class CapacityError(ConflictError):
    code = "capacity_full"
    default_message = "That shift is already at capacity."


class OverlapError(ConflictError):
    code = "overlap"
    default_message = "That shift overlaps another active signup."


class DuplicateSignupError(ConflictError):
    code = "duplicate_signup"
    default_message = "You already have an active signup for that shift."


class InvalidStateError(ConflictError):
    code = "invalid_state"
    default_message = "That action is not valid for the signup's current state."


class IdempotencyConflictError(ConflictError):
    code = "idempotency_conflict"
    default_message = "That request token was already used for a different shift."


class AtomicBlockError(RuntimeError):
    """Programming error: a service was called inside an outer transaction.atomic()."""
