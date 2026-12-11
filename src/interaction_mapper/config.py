"""Configuration loading: synonym tables and the committed roster batch stub."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .models import Company, Contact, Staff
from .textnorm import normalize_key

COMPANY_SUFFIXES = ("股份有限公司", "有限责任公司", "有限公司", "公司")


def strip_company_suffix(name: str) -> str:
    key = normalize_key(name)
    for suffix in COMPANY_SUFFIXES:
        suffix_key = normalize_key(suffix)
        if key.endswith(suffix_key) and len(key) > len(suffix_key):
            return key[: -len(suffix_key)]
    return key


class SynonymTable:
    """canonical -> list of source words, queryable in both directions."""

    def __init__(self, canonical_to_words: dict[str, list[str]]) -> None:
        self.canonical_to_words = canonical_to_words
        self.lookup: dict[str, str] = {}
        for canonical, words in canonical_to_words.items():
            self.lookup[normalize_key(canonical)] = canonical
            for word in words:
                key = normalize_key(word)
                previous = self.lookup.get(key)
                if previous is not None and previous != canonical:
                    raise ValueError(f"同义词冲突: {word!r} -> {previous} / {canonical}")
                self.lookup[key] = canonical

    def resolve(self, value: str) -> str | None:
        return self.lookup.get(normalize_key(value))


def load_synonym_table(path: Path) -> SynonymTable:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise ValueError(f"同义词文件格式错误: {path}")
    normalized: dict[str, list[str]] = {}
    for canonical, words in payload.items():
        if isinstance(words, str):
            words = [words]
        normalized[str(canonical)] = [str(word) for word in (words or [])]
    return SynonymTable(normalized)


@dataclass
class Roster:
    """Committed member roster batch (here: a local stub, see README integration notes)."""

    batch_id: str
    companies: list[Company] = field(default_factory=list)
    contacts: list[Contact] = field(default_factory=list)
    staff: list[Staff] = field(default_factory=list)
    company_by_key: dict[str, Company] = field(default_factory=dict, repr=False)
    staff_by_key: dict[str, Staff] = field(default_factory=dict, repr=False)
    contact_by_key: dict[tuple[str, str], Contact] = field(default_factory=dict, repr=False)

    def find_company(self, value: str) -> Company | None:
        return self.company_by_key.get(normalize_key(value))

    def find_staff(self, value: str) -> Staff | None:
        return self.staff_by_key.get(normalize_key(value))

    def find_contact(self, company_id: str, value: str) -> Contact | None:
        return self.contact_by_key.get((company_id, normalize_key(value)))


def load_roster(path: Path) -> Roster:
    payload = json.loads(path.read_text(encoding="utf-8"))
    batch = payload.get("batch") or {}
    companies = [
        Company(
            company_id=row["company_id"],
            match_key=row["match_key"],
            name=row["name"],
            aliases=tuple(row.get("aliases") or ()),
        )
        for row in payload.get("companies") or []
    ]
    contacts = [
        Contact(
            contact_id=row["contact_id"],
            company_id=row["company_id"],
            match_key=row["match_key"],
            name=row["name"],
        )
        for row in payload.get("contacts") or []
    ]
    staff = [
        Staff(
            staff_user_id=row["staff_user_id"],
            employee_no=row["employee_no"],
            name=row["name"],
        )
        for row in payload.get("staff") or []
    ]

    roster = Roster(batch_id=str(batch.get("batch_id", "stub")), companies=companies,
                    contacts=contacts, staff=staff)
    for company in companies:
        keys = {normalize_key(company.name), strip_company_suffix(company.name), company.match_key}
        keys.update(normalize_key(alias) for alias in company.aliases)
        for key in keys:
            if key:
                roster.company_by_key.setdefault(key, company)
    for person in staff:
        roster.staff_by_key[normalize_key(person.name)] = person
    for contact in contacts:
        roster.contact_by_key[(contact.company_id, normalize_key(contact.name))] = contact
    return roster
