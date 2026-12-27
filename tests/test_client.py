from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from ibanchecker import (
    AuthenticationError,
    BadRequestError,
    BankLogo,
    IbanChecker,
    NotFoundError,
    RateLimitError,
    ValidationResult,
)


def make_session(status, body):
    resp = MagicMock()
    resp.status_code = status
    resp.json.return_value = body
    resp.reason = "reason"
    session = MagicMock()
    session.headers = {}
    session.request.return_value = resp
    return session


def test_validate_valid():
    session = make_session(
        200,
        {
            "valid": True,
            "iban": "DE89370400440532013000",
            "country": "DE",
            "bank_name": "Commerzbank AG Cologne",
            "bic": "COBADEFFXXX",
        },
    )
    client = IbanChecker(session=session)
    result = client.validate("DE89 3704 0044 0532 0130 00")

    assert isinstance(result, ValidationResult)
    assert result.valid is True
    assert bool(result) is True
    assert result.bic == "COBADEFFXXX"

    args, kwargs = session.request.call_args
    assert args[0] == "POST"
    assert args[1].endswith("/validate")
    assert kwargs["json"] == {"iban": "DE89 3704 0044 0532 0130 00"}


def test_invalid_iban_is_not_an_exception():
    session = make_session(
        200,
        {
            "valid": False,
            "iban": "DE00",
            "error": "Germany IBANs must be 22 characters. You entered 4.",
            "error_code": "INVALID_LENGTH",
        },
    )
    result = IbanChecker(session=session).validate("DE00")

    assert result.valid is False
    assert bool(result) is False
    assert result.error_code == "INVALID_LENGTH"


def test_api_key_sets_bearer_header():
    session = make_session(200, {"valid": True, "iban": "x"})
    IbanChecker(api_key="iban_test_key", session=session).validate("x")
    assert session.headers["Authorization"] == "Bearer iban_test_key"


def test_no_api_key_has_no_auth_header():
    session = make_session(200, {"valid": True, "iban": "x"})
    IbanChecker(session=session).validate("x")
    assert "Authorization" not in session.headers


def test_validate_bulk():
    session = make_session(
        200,
        {
            "count": 2,
            "valid_count": 1,
            "invalid_count": 1,
            "results": [
                {"valid": True, "iban": "DE89370400440532013000"},
                {"valid": False, "iban": "XX00", "error_code": "UNKNOWN_COUNTRY"},
            ],
        },
    )
    batch = IbanChecker(session=session).validate_bulk(
        ["DE89370400440532013000", "XX00"]
    )

    assert len(batch) == 2
    assert batch.valid_count == 1
    assert batch.invalid_count == 1
    assert batch.results[0].valid is True
    assert batch.results[1].error_code == "UNKNOWN_COUNTRY"
    assert [r.valid for r in batch] == [True, False]


def test_extract():
    session = make_session(
        200,
        {
            "count": 1,
            "valid_count": 1,
            "invalid_count": 0,
            "results": [{"valid": True, "iban": "DE89370400440532013000"}],
        },
    )
    batch = IbanChecker(session=session).extract("wire to DE89370400440532013000")
    assert batch.count == 1
    assert batch.results[0].iban == "DE89370400440532013000"


def test_get_format():
    session = make_session(
        200,
        {
            "country_code": "DE",
            "country_name": "Germany",
            "length": 22,
            "example": "DE89370400440532013000",
            "bban_fields": [
                {"label": "BLZ", "length": 8},
                {"label": "Account No.", "length": 10},
            ],
        },
    )
    fmt = IbanChecker(session=session).get_format("DE")

    assert fmt.length == 22
    assert len(fmt.bban_fields) == 2
    assert fmt.bban_fields[0].label == "BLZ"

    args, _ = session.request.call_args
    assert args[0] == "GET"
    assert args[1].endswith("/formats/de")  # lowercased


def test_lookup_bic_uppercases_path():
    session = make_session(
        200,
        {"bic": "DEUTDEFFFRA", "bic8": "DEUTDEFF", "bank_name": "Deutsche Bank AG"},
    )
    bank = IbanChecker(session=session).lookup_bic("deutdeff")
    assert bank.bic8 == "DEUTDEFF"

    args, _ = session.request.call_args
    assert args[1].endswith("/swift/DEUTDEFF")  # uppercased


def test_not_found_raises():
    session = make_session(404, {"error": "not found", "error_code": "NOT_FOUND"})
    with pytest.raises(NotFoundError) as exc_info:
        IbanChecker(session=session).lookup_bic("ZZZZZZZZ")
    assert exc_info.value.status == 404
    assert exc_info.value.error_code == "NOT_FOUND"


def test_rate_limit_raises():
    session = make_session(
        429, {"error": "quota exceeded", "error_code": "QUOTA_EXCEEDED"}
    )
    with pytest.raises(RateLimitError) as exc_info:
        IbanChecker(api_key="iban_test_key", session=session).validate(
            "DE89370400440532013000"
        )
    assert exc_info.value.error_code == "QUOTA_EXCEEDED"


def test_missing_key_raises_auth_error():
    session = make_session(
        401,
        {
            "error": "An API key is required. Get a free key (100 requests a month) at https://ibanchecker.cash/api-docs",
            "error_code": "UNAUTHORIZED",
        },
    )
    with pytest.raises(AuthenticationError) as exc_info:
        IbanChecker(session=session).validate("DE89370400440532013000")
    assert exc_info.value.status == 401
    assert exc_info.value.error_code == "UNAUTHORIZED"


def test_auth_error_raises():
    session = make_session(401, {"error": "bad key", "error_code": "UNAUTHORIZED"})
    with pytest.raises(AuthenticationError):
        IbanChecker(api_key="bad", session=session).validate("x")


def test_validate_carries_the_bank_logo():
    session = make_session(
        200,
        {
            "valid": True,
            "iban": "DE89370400440532013000",
            "bic": "COBADEFFXXX",
            "bank_logo": {
                "on_light": "https://logos.ibanchecker.cash/logos/COBADEFF-dark.svg",
                "on_dark": "https://logos.ibanchecker.cash/logos/COBADEFF-light.svg",
                "dark_needs_light_backing": False,
                "format": "svg",
            },
        },
    )
    result = IbanChecker(session=session).validate("DE89370400440532013000")
    assert isinstance(result.bank_logo, BankLogo)
    assert result.bank_logo.on_dark.endswith("COBADEFF-light.svg")
    assert result.bank_logo.dark_needs_light_backing is False
    assert result.bank_logo.format == "svg"


def test_a_bank_without_a_logo_has_none():
    session = make_session(200, {"valid": True, "iban": "TR330006100519786457841326", "bank_logo": None})
    assert IbanChecker(session=session).validate("TR330006100519786457841326").bank_logo is None
    session = make_session(200, {"valid": True, "iban": "TR330006100519786457841326"})
    assert IbanChecker(session=session).validate("TR330006100519786457841326").bank_logo is None


def test_lookup_bic_carries_the_bank_logo():
    session = make_session(
        200,
        {
            "bic": "CFTEMTM1",
            "bank_name": "OpenPayd Financial Services Malta Limited",
            "bank_logo": {
                "on_light": "https://logos.ibanchecker.cash/logos/CFTEMTM1-site.svg",
                "on_dark": "https://logos.ibanchecker.cash/logos/CFTEMTM1-site-w.svg",
                "dark_needs_light_backing": False,
                "format": "svg",
            },
        },
    )
    bank = IbanChecker(session=session).lookup_bic("CFTEMTM1")
    assert bank.bank_logo.on_light.endswith("CFTEMTM1-site.svg")


MERGED = {
    "valid": True,
    "iban": "ES0200750418150200051332",
    "payment_check": {
        "bank_status": "merged",
        "bank_code_withdrawn": False,
        "warnings": [
            {
                "code": "BANK_MERGED",
                "message": "Banco Popular was absorbed by Banco Santander.",
                "successor": "Banco Santander",
                "source": "https://www.santander.com/",
            }
        ],
    },
    "schemes": {"sct": None, "sct_inst": None, "sdd_core": None, "sdd_b2b": None, "vop": None},
}


def test_payment_check_is_typed():
    result = IbanChecker(session=make_session(200, MERGED)).validate("ES02")
    assert result.valid is True
    assert result.payment_check.bank_status == "merged"
    assert result.payment_check.bank_code_withdrawn is False
    (warning,) = result.payment_check.warnings
    assert warning.code == "BANK_MERGED"
    assert warning.successor == "Banco Santander"
    assert warning.source == "https://www.santander.com/"


def test_schemes_keep_unknown_apart_from_false():
    result = IbanChecker(session=make_session(200, MERGED)).validate("ES02")
    assert result.schemes is not None
    assert result.schemes.sct is None
    session = make_session(200, {"valid": True, "iban": "X", "schemes": {"sct": True, "sct_inst": False}})
    schemes = IbanChecker(session=session).validate("X").schemes
    assert (schemes.sct, schemes.sct_inst, schemes.vop) == (True, False, None)


@pytest.mark.parametrize("body", [{}, {"payment_check": None, "schemes": None}])
def test_payment_fields_are_none_below_their_plan(body):
    session = make_session(200, {"valid": True, "iban": "X", **body})
    result = IbanChecker(session=session).validate("X")
    assert result.payment_check is None
    assert result.schemes is None


def test_bulk_sends_an_idempotency_key_only_when_given():
    body = {"count": 1, "valid_count": 1, "invalid_count": 0, "results": [MERGED]}
    session = make_session(200, body)
    client = IbanChecker(session=session)
    batch = client.validate_bulk(["ES02"], idempotency_key="0f8fad5b-d9cb-469f-a165-70867728950e")
    headers = session.request.call_args.kwargs["headers"]
    assert headers == {"Idempotency-Key": "0f8fad5b-d9cb-469f-a165-70867728950e"}
    assert batch.results[0].payment_check.warnings[0].code == "BANK_MERGED"
    client.validate_bulk(["ES02"])
    assert session.request.call_args.kwargs["headers"] is None


def test_payment_qr_returns_the_image_and_sends_only_what_was_given():
    session = make_session(200, {})
    session.request.return_value.content = b"\x89PNG\r\n\x1a\n\x00\xff"
    image = IbanChecker(session=session).payment_qr(
        "DE89370400440532013000",
        "Example GmbH",
        amount=Decimal("49.90"),
        reference="Invoice 2026-118",
        format="png",
    )
    assert image == b"\x89PNG\r\n\x1a\n\x00\xff"
    args, kwargs = session.request.call_args
    assert args[0] == "POST" and args[1].endswith("/qr")
    assert kwargs["json"] == {
        "iban": "DE89370400440532013000",
        "name": "Example GmbH",
        "amount": "49.90",
        "reference": "Invoice 2026-118",
        "format": "png",
        "size": 512,
    }


def test_a_refused_qr_field_is_named():
    session = make_session(
        400, {"error": "The amount is too large.", "error_code": "INVALID_QR_FIELD", "field": "amount"}
    )
    with pytest.raises(BadRequestError) as info:
        IbanChecker(session=session).payment_qr("DE89370400440532013000", "Example GmbH", amount=10**12)
    assert info.value.error_code == "INVALID_QR_FIELD"
    assert info.value.response["field"] == "amount"


def test_lookup_bic_carries_the_register_fields():
    session = make_session(
        200,
        {
            "bic": "HYVEDEMM",
            "address": "Arabellastraße 12",
            "postal_code": "81925",
            "schemes": {"sct": True, "sct_inst": True, "sdd_core": True, "sdd_b2b": True, "vop": True},
            "lei": "2ZCNRR8UK83OBTEK2170",
            "lei_lapsed_since": None,
            "registered_office": {
                "address": "Arabellastr. 12, 81925 München",
                "postal_code": "81925",
                "city": "München",
                "country_code": "DE",
                "source": "gleif",
            },
            "parent_company": {
                "name": "UniCredit S.p.A.",
                "legal_name": None,
                "country_code": "IT",
                "country_name": "Italy",
                "lei": "549300TRUWO2CD2G5692",
            },
        },
    )
    bank = IbanChecker(session=session).lookup_bic("HYVEDEMM")
    assert bank.schemes.vop is True
    assert bank.registered_office.city == "München"
    assert bank.parent_company.name == "UniCredit S.p.A."
    assert bank.lei_lapsed_since is None
