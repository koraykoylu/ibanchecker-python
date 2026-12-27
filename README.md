# ibanchecker

Official Python client for the [ibanchecker.cash](https://ibanchecker.cash) IBAN validation API.

Validate IBANs across 92 countries, one at a time or up to 10,000 in one request, see what to read before you pay an account, extract IBANs from free text, look up country format specifications, resolve SWIFT/BIC codes, and draw payment QR codes. No IBAN data is stored or logged; all validation runs in memory at the edge.

## Install

```bash
pip install ibanchecker
```

## Quick start

Every call except the country format lookup needs an API key. A free key covers single IBAN validation, 100 requests a month; request one at [ibanchecker.cash/api-docs](https://ibanchecker.cash/api-docs) and it arrives by email in seconds.

```python
import os

from ibanchecker import IbanChecker

client = IbanChecker(os.environ["IBANCHECKER_API_KEY"])

result = client.validate("DE89 3704 0044 0532 0130 00")
if result:                      # ValidationResult is truthy when valid
    print(result.country_name)  # "Germany"
    print(result.bank_name)     # "Commerzbank AG Cologne"
    print(result.bic)           # "COBADEFFXXX"
else:
    print(result.error)         # human-readable reason
    print(result.error_code)    # e.g. "INVALID_LENGTH"
```

## Authentication

Every method except `get_format()` requires an API key, including `lookup_bic()`, which used to work without one. Without a key the API answers HTTP 401 and the client raises `AuthenticationError`. The key is sent as `Authorization: Bearer <key>`.

What a key can call follows its plan:

- A free key covers single IBAN validation (`validate()`), 100 requests a month. Get one at [ibanchecker.cash/api-docs](https://ibanchecker.cash/api-docs). Paid plans with higher quotas are at [ibanchecker.cash/pricing](https://ibanchecker.cash/pricing).
- `validate_bulk()`, `lookup_bic()` and `payment_qr()` need the Basic plan or above (Basic, Starter, Growth, Enterprise).
- One bulk call takes 500 IBANs on Basic, 2,500 on Starter and 10,000 on Growth and Enterprise.
- `payment_check` on a result is filled from the Basic plan, `schemes` from the Starter plan.
- `extract()` needs the Growth plan or above (Growth, Enterprise).
- A key whose email address has a verified account at [ibanchecker.cash/dashboard](https://ibanchecker.cash/dashboard) can try the methods its plan lacks: `validate_bulk()` with up to 10 IBANs per call, `lookup_bic()`, `payment_qr()`, and `extract()` with up to 5,000 characters per call. This applies to any plan without the feature; a Basic key with a verified account can try `extract()`, for example. A call over the size the plan or the trial takes gets HTTP 400 with `error_code` `"TOO_MANY_IBANS"` (bulk) or `"TEXT_TOO_LONG"` (extraction), raised as `BadRequestError`.

A call outside the key's plan gets HTTP 403 with `error_code` `"PLAN_REQUIRED"`. The client has no dedicated class for this status and raises `APIError`; `e.status` is `403` and `e.response` holds the JSON body, including `required_plan` (`"basic"` or `"growth"`) and `upgrade_url` (`https://ibanchecker.cash/pricing`).

Quota and rate limits:

- Bulk validation and extraction count one request per IBAN: `validate_bulk()` counts one for each IBAN in the call, and `extract()` counts one for each IBAN found (at least one per call). `validate()`, `lookup_bic()` and `payment_qr()` count one request each.
- A call that costs more than the requests left this month fails with HTTP 429 and `error_code` `"QUOTA_EXCEEDED"`. The quota is shared by all keys of the same email address and resets on the 1st of the next month (UTC).
- `get_format()` also works without a key. It is limited to 100 requests an hour per IP, with or without one (HTTP 429, `error_code` `"RATE_LIMIT_EXCEEDED"`, beyond that). This hourly limit applies only to `get_format()`.

```python
client = IbanChecker("iban_your_api_key")
```

The client can also be used as a context manager so the underlying HTTP session is closed cleanly:

```python
with IbanChecker("iban_your_api_key") as client:
    result = client.validate("GB29 NWBK 6016 1331 9268 19")
```

## Methods

| Method | Description | API key |
| --- | --- | --- |
| `validate(iban)` | Validate a single IBAN. Returns a `ValidationResult`. | Required (any key, including a free one) |
| `validate_bulk(ibans, idempotency_key=None)` | Validate a list: 500 IBANs on Basic, 2,500 on Starter, 10,000 on Growth and Enterprise. Returns a `BatchResult`. | Required (Basic plan or above) |
| `extract(text)` | Find and validate IBANs in free text (up to 50,000 chars). Returns a `BatchResult`. | Required (Growth plan or above) |
| `get_format(country)` | IBAN format spec for an ISO country code. Returns a `FormatSpec`. | Optional |
| `lookup_bic(bic)` | Resolve an 8 or 11 character BIC. Returns a `BankRecord`. | Required (Basic plan or above) |
| `payment_qr(iban, name, ...)` | Draw the EPC payment QR code for a SEPA account. Returns the image as `bytes`. | Required (Basic plan or above) |

A key with a verified account can try `validate_bulk()` (up to 10 IBANs per call), `lookup_bic()`, `payment_qr()` and `extract()` (up to 5,000 characters per call) when its plan lacks them; see [Authentication](#authentication).

### Bulk validation

```python
batch = client.validate_bulk([
    "DE89370400440532013000",
    "GB29NWBK60161331926819",
    "XX00",
])
print(batch.valid_count, "of", batch.count, "valid")
for r in batch:                 # iterate results in input order
    print(r.iban, r.valid)
```

A call that timed out may still have been charged. Send an idempotency key with it, and the same key with the same list is answered again within 24 hours without using more requests. The key is 16 to 128 visible ASCII characters, a UUID for example. The default timeout is 10 seconds; give the client a longer one for a list of thousands.

```python
import uuid

client = IbanChecker("iban_your_api_key", timeout=60)
key = str(uuid.uuid4())         # keep it with the list until you have the answer
batch = client.validate_bulk(ibans, idempotency_key=key)
```

### Payment check

`result.payment_check` holds what to read before you pay a valid IBAN: `bank_status` (`"active"`, `"merged"`, `"closed"`, or `None` when no bank is held for the code), `bank_code_withdrawn`, and `warnings`. A warning has a `code` (`BANK_MERGED`, `BANK_CLOSED`, `BANK_CODE_WITHDRAWN`, `BANK_NOTICE`, `SORT_CODE_MISMATCH`, `NATIONAL_CHECK_FAILED`), a `message`, and, where one is held, the bank's `successor` and the `source` of the notice.

None of it changes `valid`, and it does not say whether the account exists or whose it is. It comes with the Basic plan and above; below it, on trial calls and on an invalid IBAN it is `None`.

```python
result = client.validate("ES0200750418150200051332")
if result.payment_check:
    for w in result.payment_check.warnings:
        print(w.code, w.message)      # BANK_MERGED Banco Popular was absorbed by ...
        print(w.successor, w.source)  # Banco Santander https://www.santander.com/...
```

### Payment schemes

`result.schemes` tells whether the bank takes part in SEPA Credit Transfer (`sct`), SEPA Instant (`sct_inst`), the two direct debit schemes (`sdd_core`, `sdd_b2b`) and Verification of Payee (`vop`), as the EPC registers stand on the day of the call. Each is `True`, `False` or `None` when it is not known; all five are `None` for a bank that has closed or merged.

It comes with the Starter plan and above; below it, on trial calls and when the bank is not in the directory it is `None`. `lookup_bic()` returns the same `schemes` from the Basic plan.

```python
if result.schemes and result.schemes.sct_inst:
    print("The bank takes instant payments")
```

### Payment QR code

`payment_qr()` draws the EPC payment QR code, also called GiroCode, that banking apps read to fill in a SEPA transfer. It returns the image itself, an SVG or a PNG.

```python
from decimal import Decimal

png = client.payment_qr(
    "DE89370400440532013000",
    "Example GmbH",             # the beneficiary
    amount=Decimal("49.90"),    # euros
    reference="Invoice 2026-118",
    format="png",               # "svg" by default
    size=512,                   # pixels, 128 to 2048
)
with open("invoice.png", "wb") as f:
    f.write(png)
```

A code carries `reference` (free text) or `structured_reference` (ISO 11649, `RF...`), not both. `bic`, `purpose` and `info` are optional. A field that cannot go into the code raises `BadRequestError` with `error_code` `"INVALID_QR_FIELD"` and its name in `e.response["field"]`, and uses no request. Nothing is stored.

### Extract from text

```python
batch = client.extract("Please wire to DE89 3704 0044 0532 0130 00 by Friday.")
for r in batch:
    print(r.iban, r.bank_name)
```

### Country format and BIC lookup

`get_format()` also works without a key (100 requests an hour per IP, with or without one). `lookup_bic()` needs a key on the Basic plan or above, or a key with a verified account:

```python
fmt = IbanChecker().get_format("DE")    # no key needed
print(fmt.length, fmt.example)          # 22 'DE89370400440532013000'

client = IbanChecker("iban_your_api_key")
bank = client.lookup_bic("DEUTDEFF")
print(bank.bank_name, bank.city)        # 'Deutsche Bank AG Frankfurt' 'FRANKFURT AM MAIN'
```

### Bank logo

`result.bank_logo` and `bank.bank_logo` are a `BankLogo` or `None`. It carries the mark the ibanchecker.cash result card shows: a file for light backgrounds, a file for dark backgrounds (the same URL when one file reads on both), whether the dark file needs a light chip behind it, and the format (`svg`, `png` or `webp`). Logos come with the Basic plan and above: on the Free plan, trial calls included, the field is always `None`. On a paid plan it is `None` when no verified logo is held for the bank (every logo is checked by hand against the bank's current mark, so not every bank has one yet) or when the bank code belongs to an institution other than the BIC's holder. The logos are the banks' trademarks, provided to identify the bank.

```python
if result.bank_logo:
    print(result.bank_logo.on_light, result.bank_logo.on_dark)
    print(result.bank_logo.dark_needs_light_backing, result.bank_logo.format)
```

## Error handling

A malformed IBAN is **not** an exception: `validate()` returns a `ValidationResult` with `valid=False`. Exceptions are raised when the API refuses the request (400, an empty `iban` included), the key (401, also when it is missing on any method except `get_format`) or the plan (403), when a country code or BIC is not found (404), when a limit is reached (429), and on server-side or transport problems:

```python
from ibanchecker import IbanChecker, APIError, AuthenticationError, RateLimitError, NotFoundError

client = IbanChecker("iban_your_api_key")
try:
    bank = client.lookup_bic("ZZZZZZZZ")
except NotFoundError:
    print("No bank for that BIC")
except RateLimitError as e:
    print("Limit reached:", e.message)  # e.error_code: "QUOTA_EXCEEDED" or "RATE_LIMIT_EXCEEDED"
except AuthenticationError:
    print("Missing or invalid API key")
except APIError as e:
    if e.error_code != "PLAN_REQUIRED":
        raise
    print("Needs the", e.response["required_plan"], "plan:", e.response["upgrade_url"])
```

All exceptions derive from `IbanCheckerError` and carry `.status`, `.error_code`, and `.response`. A status without its own class, such as HTTP 403 (`"PLAN_REQUIRED"`) or a 5xx, is raised as `APIError`.

## Links

- Website: https://ibanchecker.cash
- API documentation and free key: https://ibanchecker.cash/api-docs
- Pricing: https://ibanchecker.cash/pricing
- OpenAPI spec: https://ibanchecker.cash/openapi.json
- Free online tools: https://ibanchecker.cash/tools

## License

MIT
