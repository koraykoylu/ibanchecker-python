# Changelog

## 0.3.0

- `payment_check` on `ValidationResult` (Basic plan and above): the bank's status, whether its code has been withdrawn, and the warnings to read before paying the account, each with its source where one is held
- `schemes` on `ValidationResult` (Starter plan and above) and on `BankRecord`: the bank's place in the EPC registers for SCT, SCT Inst, SDD Core, SDD B2B and Verification of Payee
- `payment_qr()`: the EPC payment QR code (GiroCode) for a SEPA account, as an SVG or PNG image
- `validate_bulk()` takes an `idempotency_key`, so a call that timed out can be sent again without being charged twice
- `national_check_valid` on `ValidationResult`, and `address`, `postal_code`, `lei`, `lei_lapsed_since`, `registered_office` and `parent_company` on `BankRecord`
- One bulk call takes 500 IBANs on the Basic plan, 2,500 on Starter and 10,000 on Growth and Enterprise. The limit is the API's, so earlier versions of this client have it too

## 0.2.1

Documentation only; the client's behaviour is unchanged.

- The limit of 100 requests an hour on `get_format` is per IP and applies with or without a key
- The monthly quota is shared by all keys of the same email address
- The error docs name HTTP 400 (an empty IBAN passed to `validate` included) and HTTP 404 beside the other refusals
- Bank logos come with the Basic plan and above; on the Free plan and on trial calls the logo field is empty

## 0.2.0

- `bank_logo` on `ValidationResult` and `BankRecord`, as a new `BankLogo` type: the bank's logo, from the API's new `bank_logo` field on validation, bulk validation, extraction and BIC lookup. It holds a file for light and for dark backgrounds, whether the dark file needs a light backing, and the format; it is empty when no verified logo is held for the bank

## 0.1.2

- Documentation: every method except `get_format` now requires an API key. `lookup_bic` no longer works without one (the API answers HTTP 401, raised as `AuthenticationError`).
- Documentation: what a key can call follows its plan. A free key covers `validate` (100 requests a month); `validate_bulk` and `lookup_bic` need the Basic plan or above; `extract` needs the Growth plan or above.
- Documentation: a key whose email address has a verified account can try the methods its plan lacks: `validate_bulk` up to 10 IBANs per call, `lookup_bic`, and `extract` up to 5,000 characters per call. A trial call over those sizes gets HTTP 400 (`TOO_MANY_IBANS` or `TEXT_TOO_LONG`), raised as `BadRequestError`.
- Documentation: a call outside the key's plan gets HTTP 403 with `error_code` `PLAN_REQUIRED`, raised as `APIError`; `response` holds `required_plan` and `upgrade_url`.
- Documentation: `validate_bulk` counts one request per IBAN and `extract` one per IBAN found (at least one per call). A call that costs more than the requests left this month gets HTTP 429 `QUOTA_EXCEEDED`.
- Documentation: the hourly keyless limit (`RATE_LIMIT_EXCEEDED`) now applies only to `get_format`.
- No change to the client's behaviour.

## 0.1.1

- Documentation: `validate`, `validate_bulk` and `extract` now require an API key (the API answers HTTP 401 without one, raised as `AuthenticationError`). A free key covers 100 requests a month.
- Documentation: `get_format` and `lookup_bic` still work without a key, limited to 100 requests an hour per IP.
- Documentation: `RateLimitError` covers both the monthly quota (`QUOTA_EXCEEDED`) and the hourly keyless limit (`RATE_LIMIT_EXCEEDED`).
- No change to the client's behaviour.

## 0.1.0

- Initial release.
- `IbanChecker` client with `validate`, `validate_bulk`, `extract`, `get_format`, and `lookup_bic`.
- Typed dataclass results (`ValidationResult`, `BatchResult`, `FormatSpec`, `BankRecord`).
- Typed exceptions (`BadRequestError`, `AuthenticationError`, `NotFoundError`, `RateLimitError`, `APIError`).
- Optional API key, configurable base URL and timeout, context-manager support.
