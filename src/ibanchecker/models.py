from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any, Dict, List, Optional


def _filtered(cls, data: Dict[str, Any]) -> Dict[str, Any]:
    known = {f.name for f in fields(cls) if f.name != "raw"}
    return {k: v for k, v in data.items() if k in known}


@dataclass
class BankLogo:
    """The bank's logo as the ibanchecker.cash result card shows it.

    ``on_light`` is drawn on a light background and ``on_dark`` on a dark one
    (the same URL when one file reads on both). When
    ``dark_needs_light_backing`` is true, ``on_dark`` has no dark variant and
    should sit on a light chip. ``format`` is ``svg``, ``png`` or ``webp``.
    The logos are the banks' trademarks, provided to identify the bank.
    """

    on_light: str = ""
    on_dark: str = ""
    dark_needs_light_backing: bool = False
    format: str = ""
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["BankLogo"]:
        if not data:
            return None
        return cls(raw=data, **_filtered(cls, data))


@dataclass
class PaymentWarning:
    """One thing to read before paying the account.

    ``code`` is ``BANK_MERGED``, ``BANK_CLOSED``, ``BANK_CODE_WITHDRAWN``,
    ``BANK_NOTICE``, ``SORT_CODE_MISMATCH`` or ``NATIONAL_CHECK_FAILED``.
    ``successor`` is the bank that took over, where one is held, and
    ``source`` the address the notice comes from.
    """

    code: str = ""
    message: str = ""
    successor: Optional[str] = None
    source: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PaymentWarning":
        return cls(raw=data, **_filtered(cls, data))


@dataclass
class PaymentCheck:
    """The bank's standing and the warnings a payer should read.

    ``bank_status`` is ``active``, ``merged`` or ``closed``, and ``None`` when
    no bank is held for the code. ``bank_code_withdrawn`` is true when the
    national register has withdrawn the bank code while the institution goes
    on. None of it changes ``valid``, and it does not say whether the account
    exists or whose it is.
    """

    bank_status: Optional[str] = None
    bank_code_withdrawn: Optional[bool] = None
    warnings: List[PaymentWarning] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["PaymentCheck"]:
        if not data:
            return None
        payload = _filtered(cls, data)
        payload["warnings"] = [
            PaymentWarning.from_dict(w) for w in data.get("warnings") or []
        ]
        return cls(raw=data, **payload)


@dataclass
class SchemeParticipation:
    """The bank's place in the EPC registers on the day of the call.

    ``sct`` is SEPA Credit Transfer, ``sct_inst`` SEPA Instant, ``sdd_core``
    and ``sdd_b2b`` the two direct debit schemes, and ``vop`` readiness to
    answer Verification of Payee requests. A flag is ``None`` when it is not
    known, and all five are ``None`` for a bank that has closed or merged.
    """

    sct: Optional[bool] = None
    sct_inst: Optional[bool] = None
    sdd_core: Optional[bool] = None
    sdd_b2b: Optional[bool] = None
    vop: Optional[bool] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(
        cls, data: Optional[Dict[str, Any]]
    ) -> Optional["SchemeParticipation"]:
        if not data:
            return None
        return cls(raw=data, **_filtered(cls, data))


@dataclass
class ValidationResult:
    """Result of validating a single IBAN.

    ``valid`` is the primary flag. When it is ``False`` only ``iban``,
    ``formatted``, ``country``, ``country_name``, ``error`` and
    ``error_code`` are populated. The result is truthy when the IBAN is valid,
    so ``if client.validate(x):`` works as expected.

    ``payment_check`` comes with the Basic plan and above and ``schemes`` with
    the Starter plan and above; both are ``None`` below those plans, on trial
    calls and on an invalid IBAN, and ``schemes`` also when the bank is not in
    the directory. ``national_check_valid`` is advisory and never changes
    ``valid``.
    """

    valid: bool = False
    iban: str = ""
    formatted: Optional[str] = None
    check_digits: Optional[str] = None
    bban: Optional[str] = None
    country: Optional[str] = None
    country_name: Optional[str] = None
    bank_name: Optional[str] = None
    bank_type: Optional[str] = None
    bic: Optional[str] = None
    bank_city: Optional[str] = None
    bank_logo: Optional[BankLogo] = None
    bank_code: Optional[str] = None
    branch_code: Optional[str] = None
    account_number: Optional[str] = None
    national_check_valid: Optional[bool] = None
    currency: Optional[str] = None
    currency_name: Optional[str] = None
    transfer_type: Optional[str] = None
    sepa: Optional[bool] = None
    flag: Optional[str] = None
    payment_check: Optional[PaymentCheck] = None
    schemes: Optional[SchemeParticipation] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ValidationResult":
        payload = _filtered(cls, data)
        payload["bank_logo"] = BankLogo.from_dict(data.get("bank_logo"))
        payload["payment_check"] = PaymentCheck.from_dict(data.get("payment_check"))
        payload["schemes"] = SchemeParticipation.from_dict(data.get("schemes"))
        return cls(raw=data, **payload)

    def __bool__(self) -> bool:
        return bool(self.valid)


@dataclass
class BatchResult:
    """Result of a bulk validation or text extraction call.

    Holds the per-IBAN :class:`ValidationResult` list plus the summary counts.
    Supports ``len()`` and iteration over the results directly.
    """

    count: int = 0
    valid_count: int = 0
    invalid_count: int = 0
    results: List[ValidationResult] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BatchResult":
        return cls(
            count=data.get("count", 0),
            valid_count=data.get("valid_count", 0),
            invalid_count=data.get("invalid_count", 0),
            results=[ValidationResult.from_dict(r) for r in data.get("results", [])],
            raw=data,
        )

    def __iter__(self):
        return iter(self.results)

    def __len__(self) -> int:
        return len(self.results)


@dataclass
class BbanField:
    label: Optional[str] = None
    length: Optional[int] = None
    type: Optional[str] = None
    description: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BbanField":
        return cls(raw=data, **_filtered(cls, data))


@dataclass
class FormatSpec:
    """IBAN format specification for a single country."""

    country_code: Optional[str] = None
    country_name: Optional[str] = None
    length: Optional[int] = None
    currency: Optional[str] = None
    currency_name: Optional[str] = None
    sepa: Optional[bool] = None
    swift: Optional[bool] = None
    format_string: Optional[str] = None
    example: Optional[str] = None
    bban_fields: List[BbanField] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FormatSpec":
        payload = _filtered(cls, data)
        payload["bban_fields"] = [
            BbanField.from_dict(f) for f in data.get("bban_fields", [])
        ]
        return cls(raw=data, **payload)


@dataclass
class RegisteredOffice:
    """The registered office as a public register gives it.

    ``address`` is the whole address on one line. ``source`` names the
    register: ``gleif`` or ``giava`` (Banca d'Italia). For a foreign bank's
    branch it can be the bank's office abroad.
    """

    address: str = ""
    postal_code: Optional[str] = None
    city: Optional[str] = None
    country_code: str = ""
    source: str = ""
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(
        cls, data: Optional[Dict[str, Any]]
    ) -> Optional["RegisteredOffice"]:
        if not data:
            return None
        return cls(raw=data, **_filtered(cls, data))


@dataclass
class ParentCompany:
    """The group the bank belongs to."""

    name: str = ""
    legal_name: Optional[str] = None
    country_code: str = ""
    country_name: str = ""
    lei: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["ParentCompany"]:
        if not data:
            return None
        return cls(raw=data, **_filtered(cls, data))


@dataclass
class BankRecord:
    """Bank identification for a SWIFT/BIC code.

    ``parent_company`` is ``None`` when no parent is held, which does not mean
    the bank is independent.
    """

    bic: Optional[str] = None
    bic8: Optional[str] = None
    bank_code: Optional[str] = None
    country_code: Optional[str] = None
    location_code: Optional[str] = None
    branch_code: Optional[str] = None
    bank_name: Optional[str] = None
    bank_logo: Optional[BankLogo] = None
    city: Optional[str] = None
    country_name: Optional[str] = None
    sepa: Optional[bool] = None
    type: Optional[str] = None
    status: Optional[str] = None
    address: Optional[str] = None
    postal_code: Optional[str] = None
    schemes: Optional[SchemeParticipation] = None
    lei: Optional[str] = None
    lei_lapsed_since: Optional[str] = None
    registered_office: Optional[RegisteredOffice] = None
    parent_company: Optional[ParentCompany] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BankRecord":
        payload = _filtered(cls, data)
        payload["bank_logo"] = BankLogo.from_dict(data.get("bank_logo"))
        payload["schemes"] = SchemeParticipation.from_dict(data.get("schemes"))
        payload["registered_office"] = RegisteredOffice.from_dict(
            data.get("registered_office")
        )
        payload["parent_company"] = ParentCompany.from_dict(data.get("parent_company"))
        return cls(raw=data, **payload)
