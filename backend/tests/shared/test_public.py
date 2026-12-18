"""Tests for the public door of the shared module (PR 1.1.5)."""

from app.shared import public


# Other modules may use exactly these names from shared (DESIGN section 6).
def test_public_exposes_the_documented_shared_api() -> None:
    expected = {
        "AppError",
        "ErrorCode",
        "get_request_id",
        "mask",
        "today",
        "get_session",
        "get_redis",
    }

    assert expected <= set(dir(public))


# The public names are the real objects, not copies.
def test_public_names_are_the_same_objects_as_the_internals() -> None:
    from app.shared import clock, errors, masking

    assert public.today is clock.today
    assert public.mask is masking.mask
    assert public.AppError is errors.AppError
