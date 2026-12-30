"""JSON 404 response view used by URL resolution and error handling."""

from __future__ import annotations

from django.http import HttpRequest, JsonResponse


class NotFoundView:
    """Class-based callable returning the standard JSON ``not_found`` envelope."""

    status_code = 404
    code = "not_found"
    message = "Resource not found."

    def __call__(self, request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
        return JsonResponse(
            {"error": {"code": self.code, "message": self.message, "details": {}}},
            status=self.status_code,
        )


not_found = NotFoundView()
