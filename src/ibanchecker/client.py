from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Iterable, Optional, Union

import requests

from ._version import __version__
from .errors import (
    APIError,
    AuthenticationError,
    BadRequestError,
    IbanCheckerError,
    NotFoundError,
    RateLimitError,
)
from .models import BankRecord, BatchResult, FormatSpec, ValidationResult

DEFAULT_BASE_URL = "https://ibanchecker.cash/api/v1"

_STATUS_ERRORS = {
    400: BadRequestError,
    401: AuthenticationError,
    404: NotFoundError,
    429: RateLimitError,
}


class IbanChecker:
    """Client for the ibanchecker.cash IBAN validation API.

    Validate IBANs across 92 countries, one at a time or up to 10,000 in one
    request, extract IBANs from free text, look up country format
    specifications, resolve SWIFT/BIC codes, and draw payment QR codes.

    Every method except ``get_format`` requires an API key; without one it
    raises ``AuthenticationError``. What a key can call follows its plan: a
    free key covers ``validate`` (100 requests a month, get one at
    https://ibanchecker.cash/api-docs), ``validate_bulk``, ``lookup_bic`` and
    ``payment_qr`` need the Basic plan or above, and ``extract`` needs the
    Growth plan or above. A key whose email address has a verified account at
    https://ibanchecker.cash/dashboard can try the methods its plan lacks
    (bulk up to 10 IBANs, extraction up to 5,000 characters per call). A call
    outside the key's plan raises ``APIError`` with status 403 and
    ``error_code`` ``"PLAN_REQUIRED"``. ``get_format`` also works without a
    key; it is limited to 100 requests an hour per IP, with or without one. The
    monthly quota is shared by all keys of the same email address.

    Example::

        import os

        from ibanchecker import IbanChecker

        client = IbanChecker(os.environ["IBANCHECKER_API_KEY"])
        result = client.validate("DE89 3704 0044 0532 0130 00")
        if result:
            print(result.bank_name, result.bic)
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 10.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._owns_session = session is None
        self._session = session or requests.Session()
        self._session.headers.update(
            {
                "User-Agent": "ibanchecker-python/{}".format(__version__),
                "Accept": "application/json",
            }
        )
        if api_key:
            self._session.headers["Authorization"] = "Bearer {}".format(api_key)

    # -- lifecycle -------------------------------------------------------

    def __enter__(self) -> "IbanChecker":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    # -- endpoints -------------------------------------------------------

    def validate(self, iban: str) -> ValidationResult:
        """Validate a single IBAN. Returns a result with ``valid=False`` for a
        malformed IBAN (this is not an error); it raises on a bad request
        such as an empty string (HTTP 400), and on auth, quota, server or
        transport problems. Works with any key, including a free one, and
        counts one request."""
        return ValidationResult.from_dict(
            self._request("POST", "/validate", json={"iban": iban})
        )

    def validate_bulk(
        self, ibans: Iterable[str], *, idempotency_key: Optional[str] = None
    ) -> BatchResult:
        """Validate a list of IBANs in one request. Results come back in the
        same order as the input.

        One call takes 500 IBANs on the Basic plan, 2,500 on Starter and 10,000
        on Growth and Enterprise; a key with a verified account can try it with
        up to 10. Counts one request per IBAN.

        ``idempotency_key`` makes a retry safe: the same key with the same list
        is answered again within 24 hours without using more requests. It is 16
        to 128 visible ASCII characters, a UUID for example."""
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        return BatchResult.from_dict(
            self._request(
                "POST", "/validate/bulk", json={"ibans": list(ibans)}, headers=headers
            )
        )

    def payment_qr(
        self,
        iban: str,
        name: str,
        *,
        amount: Union[Decimal, float, int, str, None] = None,
        reference: Optional[str] = None,
        structured_reference: Optional[str] = None,
        bic: Optional[str] = None,
        purpose: Optional[str] = None,
        info: Optional[str] = None,
        format: str = "svg",
        size: int = 512,
    ) -> bytes:
        """Draw the EPC payment QR code (GiroCode) for a SEPA account and return
        the image as bytes: an SVG, or a PNG with ``format="png"``.

        ``name`` is the beneficiary. ``amount`` is in euros. ``reference`` is
        free text and ``structured_reference`` an ISO 11649 reference (RF...);
        a code carries one of the two. ``bic`` is needed for an account outside
        the EEA whose bank the API does not hold. ``purpose`` is a purpose code
        of up to four characters, ``info`` a note to the payer, and ``size``
        the width in pixels, 128 to 2048.

        Needs a key on the Basic plan or above, or a key with a verified
        account. Counts one request; a refused field raises
        ``BadRequestError`` and counts none. Nothing is stored."""
        body: Dict[str, Any] = {
            "iban": iban,
            "name": name,
            "amount": str(amount) if isinstance(amount, Decimal) else amount,
            "reference": reference,
            "structured_reference": structured_reference,
            "bic": bic,
            "purpose": purpose,
            "info": info,
            "format": format,
            "size": size,
        }
        return self._send(
            "POST",
            "/qr",
            json={k: v for k, v in body.items() if v is not None},
            headers={"Accept": "image/svg+xml, image/png, application/json"},
        ).content

    def extract(self, text: str) -> BatchResult:
        """Scan free text (emails, invoices) for IBAN-shaped strings and
        validate each candidate. Up to 50,000 characters per request.

        Needs a key on the Growth plan or above; a key with a verified account
        can try it with up to 5,000 characters per call. Counts one request per
        IBAN found, at least one per call."""
        return BatchResult.from_dict(
            self._request("POST", "/extract", json={"text": text})
        )

    def get_format(self, country: str) -> FormatSpec:
        """Return the IBAN format specification for an ISO 3166-1 alpha-2
        country code (e.g. ``"DE"``). The only method that works without a
        key; it is limited to 100 requests an hour per IP, with or without
        one."""
        return FormatSpec.from_dict(
            self._request("GET", "/formats/{}".format(country.lower()))
        )

    def lookup_bic(self, bic: str) -> BankRecord:
        """Resolve an 8 or 11 character ISO 9362 BIC to a bank record.

        Requires an API key on the Basic plan or above, or a key with a
        verified account; it no longer works without a key (the API answers
        HTTP 401, raised as ``AuthenticationError``). Counts one request."""
        return BankRecord.from_dict(
            self._request("GET", "/swift/{}".format(bic.upper()))
        )

    # -- internals -------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        return self._decode(self._send(method, path, json=json, headers=headers))

    @staticmethod
    def _decode(resp: requests.Response) -> Any:
        try:
            return resp.json()
        except ValueError:
            return {}

    def _send(
        self,
        method: str,
        path: str,
        *,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> requests.Response:
        url = "{}{}".format(self.base_url, path)
        try:
            resp = self._session.request(
                method, url, json=json, headers=headers, timeout=self.timeout
            )
        except requests.RequestException as exc:
            raise IbanCheckerError(
                "Request to {} failed: {}".format(url, exc)
            ) from exc

        if resp.status_code >= 400:
            body = self._decode(resp)
            message = (
                (body.get("error") if isinstance(body, dict) else None)
                or getattr(resp, "reason", None)
                or "HTTP {}".format(resp.status_code)
            )
            error_code = body.get("error_code") if isinstance(body, dict) else None
            error_cls = _STATUS_ERRORS.get(resp.status_code, APIError)
            raise error_cls(
                message,
                status=resp.status_code,
                error_code=error_code,
                response=body if isinstance(body, dict) else None,
            )

        return resp
