"""Development-only simulated identity.

This is the single place that knows identity is simulated. Replacing it with real
authentication should not require changes to the services.
"""

from fastapi import Request

from app.core.errors import NotAuthenticatedError


def get_authenticated_customer_id(request: Request) -> str:
    """Return the public ID of the "authenticated" customer from server-side settings."""
    customer_id = request.app.state.settings.simulated_customer_id
    if not customer_id:
        raise NotAuthenticatedError()
    return customer_id
