"""Pydantic domain models for the BunnyPsych POC.

These models are the single source of truth for the vault schema. Persistence
is handled separately by the vault; models never touch the filesystem.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Literal, Self
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from bunnypsych.names import normalize_name
from bunnypsych.patterns import TemplateError, parse_template
from bunnypsych.rules import DEFAULT_IGNORE_TITLES, DEFAULT_NICKNAME_NOISE


def utcnow() -> datetime:
    """Current time as an aware UTC datetime with second precision."""
    return datetime.now(UTC).replace(microsecond=0)


def new_id(prefix: str) -> str:
    """Create a short, prefixed, random identifier."""
    return f"{prefix}_{uuid4().hex[:12]}"


def money(value: Decimal | int | str) -> Decimal:
    """Round a monetary value to two decimal places."""
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class StrictModel(BaseModel):
    """Base model that rejects unknown fields and trims strings."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class InvoiceStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    MAIL_DRAFT_CREATED = "mail_draft_created"
    SENT = "sent"
    VOID = "void"


class InvoiceItemKind(StrEnum):
    FULL = "full"
    SLIDING_SCALE = "sliding_scale"

    @property
    def label(self) -> str:
        return "Full" if self is InvoiceItemKind.FULL else "Sliding scale"


class AppointmentStatus(StrEnum):
    UNMATCHED = "unmatched"
    AMBIGUOUS = "ambiguous"
    MATCHED = "matched"
    IGNORED = "ignored"


class LinkSource(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"
    IGNORED = "ignored"


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


class PracticeSettings(StrictModel):
    name: str = "BunnyPsych Practice"
    address: str = ""
    tax_id: str = ""
    email: str = ""
    phone: str = ""
    iban: str = ""
    bic: str = ""
    invoice_footer: str = ""

    @field_validator("iban")
    @classmethod
    def _normalise_iban(cls, value: str) -> str:
        compact = re.sub(r"[\s-]+", "", value).upper()
        if not compact:
            return ""
        if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact):
            raise ValueError("IBAN must be 15–34 characters: country code, check digits, account")
        # POC: format-only validation. Do not enforce mod-97 checksums, because test and
        # placeholder IBANs are often format-valid but have fake check digits.
        return compact

    @field_validator("bic")
    @classmethod
    def _normalise_bic(cls, value: str) -> str:
        compact = re.sub(r"\s+", "", value).upper()
        if not compact:
            return ""
        if not re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", compact):
            raise ValueError("BIC must be 8 or 11 letters/digits")
        return compact


class BillingSettings(StrictModel):
    currency: str = "EUR"
    billing_unit: Literal["session", "hour"] = "session"
    full_rate: Decimal = Field(default=Decimal("60.00"), ge=0)
    sliding_scale_rate: Decimal = Field(default=Decimal("40.00"), ge=0)
    default_item_kind: InvoiceItemKind = InvoiceItemKind.FULL
    vat_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    tax_note: str = "Tax exempt."
    payment_terms_mode: Literal["end_of_month_plus_grace"] = "end_of_month_plus_grace"
    grace_days: int = Field(default=7, ge=0, le=31)
    service_label: str = "Psychotherapy session"
    invoice_number_format: str = "{year}-{seq:04d}"
    invoice_prefix: str = ""

    @field_validator("currency")
    @classmethod
    def _normalise_currency(cls, value: str) -> str:
        code = value.strip().upper()
        if len(code) != 3 or not code.isalpha():
            raise ValueError("currency must be a three-letter ISO code")
        return code

    @field_validator("full_rate", "sliding_scale_rate")
    @classmethod
    def _round_rates(cls, value: Decimal) -> Decimal:
        return money(value)

    @field_validator("invoice_number_format")
    @classmethod
    def _require_placeholders(cls, value: str) -> str:
        if "{year}" not in value or "{seq" not in value:
            raise ValueError("number format must contain {year} and {seq}")
        return value


class GoogleAccount(StrictModel):
    """OAuth credentials for one Google account.

    The whole vault is encrypted, so these tokens are protected at rest. They
    are deliberately excluded from ``repr`` to keep them out of logs.
    """

    email: str = ""
    access_token: str = Field(min_length=1, repr=False)
    refresh_token: str = Field(default="", repr=False)
    expires_at: int = 0
    scopes: list[str] = Field(default_factory=list)
    connected_at: datetime = Field(default_factory=utcnow)


class CalendarLayer(StrictModel):
    """One calendar the therapist wants to read, plus its title patterns."""

    id: str = Field(default_factory=lambda: new_id("cal"))
    provider: Literal["mock", "google"] = "mock"
    calendar_id: str = Field(min_length=1, max_length=500)
    label: str = Field(min_length=1, max_length=200)
    timezone: str = ""
    patterns: list[str] = Field(default_factory=list)
    enabled: bool = True

    @field_validator("patterns")
    @classmethod
    def _validate_patterns(cls, value: list[str]) -> list[str]:
        cleaned = [pattern.strip() for pattern in value if pattern.strip()]
        if not cleaned:
            return []
        for pattern in cleaned:
            try:
                parse_template(pattern)
            except TemplateError as exc:
                raise ValueError(f"{pattern!r}: {exc}") from exc
        return cleaned

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        if not value:
            return ""
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown timezone: {value}") from exc
        return value


class CalendarSettings(StrictModel):
    ignore_titles: str = DEFAULT_IGNORE_TITLES
    ignore_all_day: bool = False
    lookback_days: int = Field(default=90, ge=1, le=730)
    lookahead_days: int = Field(default=30, ge=0, le=365)
    nickname_noise: list[str] = Field(default_factory=lambda: list(DEFAULT_NICKNAME_NOISE))
    timezone: str = "Europe/Budapest"
    layers: list[CalendarLayer] = Field(
        default_factory=lambda: [
            CalendarLayer(
                provider="mock",
                calendar_id="mock-demo",
                label="Mock practice calendar",
                patterns=["(nickname)"],
            )
        ]
    )
    google_client_id: str = ""
    google_client_secret: str = Field(default="", repr=False)
    google_redirect_uri: str = ""
    google_account: GoogleAccount | None = None
    # OAuth state lives in the vault because a redirect away from Streamlit
    # starts a fresh session and would otherwise lose session state.
    oauth_state: str = ""
    oauth_state_created_at: datetime | None = None
    oauth_redirect_uri: str = ""


class MailSettings(StrictModel):
    mode: Literal["eml", "proton_bridge"] = "eml"
    from_name: str = ""
    from_email: str = ""
    proton_imap_host: str = "127.0.0.1"
    proton_imap_port: int = Field(default=1143, ge=1, le=65535)
    proton_username: str = ""
    subject_template: str = "Invoice {number} – {practice_name}"
    body_template: str = (
        "Dear {client_name},\n\n"
        "Please find attached invoice {number} for the period "
        "{period_start} – {period_end}.\n\n"
        "Amount due: {total} {currency}\n"
        "Due date: {due_date}\n\n"
        "Kind regards,\n"
        "{practice_name}"
    )


class AppSettings(StrictModel):
    practice: PracticeSettings = Field(default_factory=PracticeSettings)
    billing: BillingSettings = Field(default_factory=BillingSettings)
    calendar: CalendarSettings = Field(default_factory=CalendarSettings)
    mail: MailSettings = Field(default_factory=MailSettings)


# ---------------------------------------------------------------------------
# Clients and appointments
# ---------------------------------------------------------------------------


class Client(StrictModel):
    id: str = Field(default_factory=lambda: new_id("cli"))
    display_name: str = Field(min_length=1, max_length=200)
    invoice_name: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=320)
    billing_address: str = ""
    tax_id: str = ""
    aliases: list[str] = Field(default_factory=list)
    full_rate: Decimal | None = Field(default=None, ge=0)
    sliding_scale_rate: Decimal | None = Field(default=None, ge=0)
    default_item_kind: InvoiceItemKind = InvoiceItemKind.FULL
    notes: str = ""
    archived: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        if value and (
            "@" not in value or value.startswith("@") or value.endswith("@") or " " in value
        ):
            raise ValueError("enter a valid email address")
        return value

    @field_validator("full_rate", "sliding_scale_rate")
    @classmethod
    def _round_rates(cls, value: Decimal | None) -> Decimal | None:
        return None if value is None else money(value)

    def rate_for(self, kind: InvoiceItemKind, settings: BillingSettings) -> Decimal:
        """Resolve the rate for an item, preferring client overrides."""
        if kind == InvoiceItemKind.SLIDING_SCALE:
            override, default = self.sliding_scale_rate, settings.sliding_scale_rate
        else:
            override, default = self.full_rate, settings.full_rate
        return override if override is not None else default

    @model_validator(mode="after")
    def _fill_and_clean_names(self) -> Self:
        if not self.invoice_name:
            self.invoice_name = self.display_name

        canonical = {normalize_name(self.display_name), normalize_name(self.invoice_name)}
        seen: set[str] = set()
        aliases: list[str] = []
        for alias in self.aliases:
            key = normalize_name(alias)
            if not key or key in canonical or key in seen:
                continue
            seen.add(key)
            aliases.append(alias.strip())
        self.aliases = aliases
        return self


class Appointment(StrictModel):
    id: str = Field(default_factory=lambda: new_id("apt"))
    calendar_id: str = "mock"
    event_id: str = Field(min_length=1)
    recurring_event_id: str | None = None
    nickname: str = Field(min_length=1, max_length=200)
    raw_title: str = ""
    start: datetime
    end: datetime | None = None
    status: AppointmentStatus = AppointmentStatus.UNMATCHED
    client_id: str | None = None
    link_source: LinkSource = LinkSource.AUTO
    billable: bool | None = None
    billing_note: str = ""
    invoice_id: str | None = None
    etag: str | None = None
    removed: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @model_validator(mode="after")
    def _check_times_and_link(self) -> Self:
        if self.start.tzinfo is None:
            raise ValueError("appointment start must be timezone-aware")
        if self.end is not None:
            if self.end.tzinfo is None:
                raise ValueError("appointment end must be timezone-aware")
            if self.end <= self.start:
                raise ValueError("appointment end must be after start")
        if self.status is AppointmentStatus.MATCHED and not self.client_id:
            raise ValueError("matched appointments require a client_id")
        if self.status is not AppointmentStatus.MATCHED and self.client_id is not None:
            raise ValueError(
                "unmatched, ambiguous, or ignored appointments cannot have a client_id"
            )
        return self

    @property
    def local_date(self) -> date:
        """Billing date in the event's own timezone offset."""
        return self.start.date()

    @property
    def duration_minutes(self) -> int | None:
        if self.end is None:
            return None
        return int((self.end - self.start).total_seconds() // 60)


# ---------------------------------------------------------------------------
# Invoices
# ---------------------------------------------------------------------------


class PersonSnapshot(StrictModel):
    name: str = Field(min_length=1)
    address: str = ""
    tax_id: str = ""
    email: str = ""


class InvoiceItem(StrictModel):
    kind: InvoiceItemKind = InvoiceItemKind.FULL
    appointment_id: str | None = None
    date: date
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit_price: Decimal = Field(ge=0)
    amount: Decimal = Field(default=Decimal("0.00"), ge=0)

    @model_validator(mode="after")
    def _derive_amount(self) -> Self:
        self.amount = money(self.quantity * self.unit_price)
        return self


class MailDraftInfo(StrictModel):
    mode: Literal["proton_bridge", "eml"]
    to: str
    subject: str
    message_id: str = ""
    path: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class Invoice(StrictModel):
    id: str = Field(default_factory=lambda: new_id("inv"))
    number: str | None = None
    client_id: str
    seller: PersonSnapshot
    buyer: PersonSnapshot
    period_start: date
    period_end: date
    issue_date: date
    due_date: date
    currency: str = "EUR"
    vat_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    items: list[InvoiceItem] = Field(default_factory=list)
    subtotal: Decimal = Field(default=Decimal("0.00"), ge=0)
    vat_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    total: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: str = ""
    status: InvoiceStatus = InvoiceStatus.DRAFT
    mail_draft: MailDraftInfo | None = None
    created_at: datetime = Field(default_factory=utcnow)
    approved_at: datetime | None = None
    sent_at: datetime | None = None

    @model_validator(mode="after")
    def _check_dates_and_totals(self) -> Self:
        if self.period_end < self.period_start:
            raise ValueError("period_end must not be before period_start")
        if self.due_date < self.issue_date:
            raise ValueError("due_date must not be before issue_date")
        self.recalculate()
        return self

    def recalculate(self) -> None:
        """Recompute line amounts and totals from quantity and unit price."""
        for item in self.items:
            item.amount = money(item.quantity * item.unit_price)
        self.subtotal = money(sum((item.amount for item in self.items), Decimal("0")))
        self.vat_amount = money(self.subtotal * self.vat_rate / Decimal("100"))
        self.total = money(self.subtotal + self.vat_amount)


# ---------------------------------------------------------------------------
# Vault document
# ---------------------------------------------------------------------------


class ActivityEntry(StrictModel):
    id: str = Field(default_factory=lambda: new_id("act"))
    at: datetime = Field(default_factory=utcnow)
    action: str = Field(min_length=1, max_length=100)
    detail: str = ""
    ref_id: str | None = None


class VaultData(StrictModel):
    schema_version: int = 1
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    settings: AppSettings = Field(default_factory=AppSettings)
    clients: list[Client] = Field(default_factory=list)
    appointments: list[Appointment] = Field(default_factory=list)
    invoices: list[Invoice] = Field(default_factory=list)
    invoice_counters: dict[str, int] = Field(default_factory=dict)
    activity: list[ActivityEntry] = Field(default_factory=list)
