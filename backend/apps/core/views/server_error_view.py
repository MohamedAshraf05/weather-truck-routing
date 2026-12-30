"""JSON 500 response view used by Django's unhandled error handling."""

from __future__ import annotations

from django.http import HttpRequest, JsonResponse


class ServerErrorView:
    """Class-based callable returning the generic ``internal_error`` envelope."""

    status_code = 500
    code = "internal_error"
    message = "An unexpected error occurred while processing the request."

    def __call__(self, request: HttpRequest) -> JsonResponse:
        return JsonResponse(
            {"error": {"code": self.code, "message": self.message, "details": {}}},
            status=self.status_code,
        )


server_error = ServerErrorView()
