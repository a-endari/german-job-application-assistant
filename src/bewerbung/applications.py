"""Application folders: creation, numbering, lookup and status."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from . import layout as layout_mod
from .config import Paths, Profile, template_path
from .documents import TARGET_NAMES
from .errors import AmbiguousApplication, ApplicationError, ApplicationNotFound, ContentError
from .util import folder_name, german_long_date, normalize, read_json, write_json

FOLLOWUP_DAYS = 10
STATE_FILENAME = "status.json"
META_FILENAME = "meta.json"
CONTENT_FILENAME = "content.json"
JOB_FILENAME = "job.md"
_NUMBER_PREFIX = re.compile(r"^(\d{1,4})\s*-\s*")
_LONG_DATE = re.compile(r"\d{1,2}\.\s+[A-ZÄÖÜ][a-zäöüß]+\s+\d{4}")
_SHORT_DATE = re.compile(r"\d{1,2}\.\d{1,2}\.\d{4}")


@dataclass
class Application:
    folder: Path
    meta: dict[str, Any]
    status: dict[str, Any]

    @property
    def number(self) -> int:
        value = self.meta.get("nummer")
        return int(value) if isinstance(value, int) else 0

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def firma(self) -> str:
        return str(self.meta.get("firma", ""))

    @property
    def titel(self) -> str:
        return str(self.meta.get("titel", ""))

    @property
    def sent_on(self) -> date | None:
        raw = self.status.get("gesendet_am")
        if not raw:
            return None
        try:
            return date.fromisoformat(str(raw))
        except ValueError:
            return None

    @property
    def followup_done_on(self) -> date | None:
        raw = self.status.get("followup_erledigt")
        if not raw:
            return None
        try:
            return date.fromisoformat(str(raw))
        except ValueError:
            return None

    @property
    def followup_date(self) -> date | None:
        if self.sent_on is None:
            return None
        return self.sent_on + timedelta(days=FOLLOWUP_DAYS)

    def followup_due(self, today: date) -> bool:
        if self.sent_on is None or self.followup_done_on is not None:
            return False
        return (today - self.sent_on).days >= FOLLOWUP_DAYS


# --------------------------------------------------------------------------
# Creation
# --------------------------------------------------------------------------


def next_number(year_dir: Path) -> int:
    highest = 0
    if year_dir.is_dir():
        for entry in year_dir.iterdir():
            match = _NUMBER_PREFIX.match(entry.name)
            if match:
                highest = max(highest, int(match.group(1)))
    return highest + 1


def create_application(
    paths: Paths,
    profile: Profile,
    *,
    firma: str,
    titel: str,
    kennziffer: str = "",
    quelle: str = "",
    url: str = "",
    day: date | None = None,
    definitions: dict[str, list[dict[str, Any]]] | None = None,
) -> Path:
    firma = firma.strip()
    titel = titel.strip()
    if not firma or not titel:
        raise ApplicationError("Firma und Titel dürfen nicht leer sein")

    day = day or date.today()
    definitions = definitions or layout_mod.load_slot_definitions(paths.base)
    templates = {key: template_path(paths, profile, key) for key in layout_mod.DOCUMENT_KEYS}

    year_dir = paths.home / str(day.year)
    year_dir.mkdir(parents=True, exist_ok=True)
    number = next_number(year_dir)
    folder = year_dir / folder_name(number, firma, titel, day)
    if folder.exists():
        raise ApplicationError(f"Ordner existiert bereits: {folder}")
    folder.mkdir(parents=True)

    meta = {
        "nummer": number,
        "firma": firma,
        "titel": titel,
        "kennziffer": kennziffer.strip(),
        "datum": day.isoformat(),
        "angelegt": datetime.now().isoformat(timespec="seconds"),
        "quelle": quelle.strip(),
        "url": url.strip(),
    }
    write_json(folder / META_FILENAME, meta)

    for doc_key, target_name in TARGET_NAMES.items():
        shutil.copy2(templates[doc_key], folder / target_name)

    layout = layout_mod.baseline_layout(templates, definitions)
    layout_mod.save_layout(folder, layout)
    slots = {key: layout_mod.slots_for(layout, key) for key in layout_mod.DOCUMENT_KEYS}

    write_json(folder / CONTENT_FILENAME, build_initial_content(profile, meta, slots, day))
    (folder / JOB_FILENAME).write_text(render_job_skeleton(meta), encoding="utf-8")
    return folder


def render_job_skeleton(meta: dict[str, Any]) -> str:
    return "\n".join(
        [
            f"# {meta.get('firma', '')} — {meta.get('titel', '')}",
            "",
            "## Eckdaten",
            "",
            f"- Firma: {meta.get('firma', '')}",
            f"- Titel: {meta.get('titel', '')}",
            "- Ort: ",
            "- Ansprechpartner: ",
            f"- Kennziffer: {meta.get('kennziffer', '')}",
            "- Gehalt im Inserat: ",
            "- Bewerbungsweg: ",
            f"- Quelle: {meta.get('quelle', '')}",
            f"- URL: {meta.get('url', '')}",
            "",
            "## Inserat",
            "",
            "<!-- Vollständigen Text der Anzeige hier einfügen. -->",
            "",
        ]
    )


# --------------------------------------------------------------------------
# Lookup
# --------------------------------------------------------------------------


def iter_applications(paths: Paths) -> list[Application]:
    if not paths.home.is_dir():
        return []
    found: list[Application] = []
    for meta_file in sorted(paths.home.rglob(META_FILENAME)):
        folder = meta_file.parent
        if any(part.startswith(".") for part in folder.relative_to(paths.home).parts):
            continue
        if folder.name == "00_Base":
            continue
        try:
            meta = read_json(meta_file)
        except ContentError:
            continue
        if not isinstance(meta, dict):
            continue
        status_file = folder / STATE_FILENAME
        status: dict[str, Any] = {}
        if status_file.exists():
            try:
                loaded = read_json(status_file)
                status = loaded if isinstance(loaded, dict) else {}
            except ContentError:
                status = {}
        found.append(Application(folder=folder, meta=meta, status=status))
    return found


def find_application(paths: Paths, target: str) -> Path:
    """Resolve a path, an exact folder name, a number or a name fragment."""
    raw = Path(target).expanduser()
    if raw.exists():
        folder = raw.resolve()
        if not folder.is_dir():
            raise ApplicationNotFound(f"{folder} ist kein Ordner")
        if not (folder / CONTENT_FILENAME).exists() and not (folder / META_FILENAME).exists():
            raise ApplicationNotFound(
                f"{folder} ist kein Bewerbungsordner (content.json/meta.json fehlen)"
            )
        return folder

    applications = iter_applications(paths)
    if not applications:
        raise ApplicationNotFound(f"Keine Bewerbungen in {paths.home} gefunden")

    needle = normalize(target).casefold()

    def number_of(app: Application) -> int | None:
        match = _NUMBER_PREFIX.match(app.name)
        return int(match.group(1)) if match else None

    tiers: list[list[Application]] = [
        [app for app in applications if normalize(app.name).casefold() == needle],
    ]
    if target.strip().isdigit():
        wanted = int(target.strip())
        tiers.append([app for app in applications if number_of(app) == wanted])
    tiers.append([app for app in applications if needle in normalize(app.name).casefold()])

    for tier in tiers:
        if len(tier) == 1:
            return tier[0].folder
        if len(tier) > 1:
            listing = "\n".join(f"  {app.folder}" for app in tier)
            raise AmbiguousApplication(
                f"{target!r} passt auf mehrere Bewerbungen:\n{listing}\n"
                "Bitte den vollständigen Ordnernamen oder Pfad angeben."
            )

    raise ApplicationNotFound(f"Keine Bewerbung gefunden für {target!r} in {paths.home}")


# --------------------------------------------------------------------------
# Status
# --------------------------------------------------------------------------


def update_status(
    folder: Path,
    *,
    gesendet: str | None = None,
    notiz: str = "",
    followup_done: bool = False,
    today: date | None = None,
) -> dict[str, Any]:
    today = today or date.today()
    path = Path(folder) / STATE_FILENAME
    status: dict[str, Any] = {}
    if path.exists():
        loaded = read_json(path)
        status = loaded if isinstance(loaded, dict) else {}

    if gesendet:
        status["gesendet_am"] = today.isoformat()
        status["kanal"] = gesendet
        status.pop("followup_erledigt", None)
    if notiz:
        status.setdefault("notizen", []).append({"datum": today.isoformat(), "text": notiz})
    if followup_done:
        status["followup_erledigt"] = today.isoformat()

    write_json(path, status)
    return status


# --------------------------------------------------------------------------
# Initial content.json
# --------------------------------------------------------------------------


def initial_slot_values(
    profile: Profile,
    slots: list[layout_mod.Slot],
    day: date,
) -> dict[str, str]:
    """Pre-fill content.json with the template text, updating only the dates."""
    values: dict[str, str] = {}
    for slot in slots:
        if slot.key == "ort_datum_lang":
            if profile.stadt:
                values[slot.key] = f"{profile.stadt}, den {german_long_date(day)}"
            elif _LONG_DATE.search(slot.expect):
                values[slot.key] = _LONG_DATE.sub(german_long_date(day), slot.expect, count=1)
            else:
                values[slot.key] = slot.expect
        elif slot.key == "ort_datum":
            if profile.stadt:
                values[slot.key] = f"{profile.stadt} {day.strftime('%d.%m.%Y')}"
            elif _SHORT_DATE.search(slot.expect):
                values[slot.key] = _SHORT_DATE.sub(day.strftime("%d.%m.%Y"), slot.expect, count=1)
            else:
                values[slot.key] = slot.expect
        else:
            values[slot.key] = slot.expect
    return values


def build_initial_content(
    profile: Profile,
    meta: dict[str, Any],
    slots_by_doc: dict[str, list[layout_mod.Slot]],
    day: date,
) -> dict[str, Any]:
    return {
        "meta": {
            "firma": meta.get("firma", ""),
            "titel": meta.get("titel", ""),
            "kennziffer": meta.get("kennziffer", ""),
            "datum": meta.get("datum", day.isoformat()),
            "ort": profile.stadt,
            "ansprechpartner": "",
            "empfaenger_email": "",
            "kanal": "",
        },
        "anschreiben": initial_slot_values(profile, slots_by_doc["anschreiben"], day),
        "lebenslauf": initial_slot_values(profile, slots_by_doc["lebenslauf"], day),
        "email": {"betreff": "", "text": ""},
        "gehalt": {"von": None, "bis": None, "mittel": None, "quelle": "", "hinweis": ""},
    }


__all__ = [
    "Application",
    "FOLLOWUP_DAYS",
    "build_initial_content",
    "create_application",
    "find_application",
    "initial_slot_values",
    "iter_applications",
    "next_number",
    "render_job_skeleton",
    "update_status",
]
