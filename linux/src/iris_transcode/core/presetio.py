"""Save / load conversion presets as XML files (Converter → "…" next to the presets list).

File format (UTF-8)::

    <?xml version="1.0" encoding="utf-8"?>
    <IrisTranscodePresets version="1">
      <Preset name="YouTube 1080p" description="H.264 + AAC">
        <Setting name="container" type="str">mp4</Setting>
        <Setting name="quality" type="int">21</Setting>
        <Setting name="alpha" type="bool">false</Setting>
        ...
      </Preset>
    </IrisTranscodePresets>

Only fields of :class:`ConvertSettings` are read; unknown names are ignored, missing ones keep their defaults,
so files stay compatible across versions. Trim/extra-argument fields are never written or read.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, fields
from pathlib import Path

from .settings import ConvertSettings

ROOT_TAG = "IrisTranscodePresets"
FORMAT_VERSION = "1"
EXCLUDED = {"trim_start", "trim_end", "extra_args"}  # features not offered by the UI
MAX_PRESET_FILE_BYTES = 2 * 1024 * 1024


class PresetFileError(ValueError):
    """The file is not a valid Iris Transcode preset file."""


@dataclass
class UserPreset:
    """A conversion preset saved by the user (name, description and settings)."""
    name: str
    description: str
    settings: ConvertSettings

    def to_dict(self) -> dict:
        """JSON-friendly form stored in the app configuration."""
        return {"name": self.name, "description": self.description, "settings": clean_settings(self.settings)}

    @classmethod
    def from_dict(cls, d: dict) -> UserPreset:
        """Rebuild a preset from :meth:`to_dict` output."""
        return cls(str(d.get("name") or "?"), str(d.get("description") or ""),
                   ConvertSettings.from_dict({k: v for k, v in (d.get("settings") or {}).items() if k not in EXCLUDED}))


def clean_settings(s: ConvertSettings) -> dict:
    """Settings as a dict without the fields the UI does not offer (trim / extra args)."""
    return {k: v for k, v in s.to_dict().items() if k not in EXCLUDED}


def _type_name(value: object) -> str:
    return "bool" if isinstance(value, bool) else "int" if isinstance(value, int) else "str"


def export_presets(path: Path | str, presets: list[UserPreset]) -> None:
    """Write presets to an XML file (see the module docstring for the format)."""
    root = ET.Element(ROOT_TAG, version=FORMAT_VERSION)
    for p in presets:
        el = ET.SubElement(root, "Preset", name=p.name, description=p.description)
        for key, value in clean_settings(p.settings).items():
            st = ET.SubElement(el, "Setting", name=key, type=_type_name(value))
            st.text = str(value).lower() if isinstance(value, bool) else str(value)
    ET.indent(root)
    ET.ElementTree(root).write(str(path), encoding="utf-8", xml_declaration=True)


def import_presets(path: Path | str) -> list[UserPreset]:
    """Read presets from an XML file; raises :class:`PresetFileError` if it is not a preset file."""
    p = Path(path)
    try:
        if p.stat().st_size > MAX_PRESET_FILE_BYTES:
            raise PresetFileError("preset file exceeds maximum allowed size (2 MB)")
        root = ET.parse(str(p)).getroot()
    except (ET.ParseError, OSError) as exc:
        raise PresetFileError(str(exc)) from exc
    if root.tag != ROOT_TAG:
        raise PresetFileError(f"root element must be <{ROOT_TAG}>, found <{root.tag}>")
    types = {f.name: f.type for f in fields(ConvertSettings)}
    defaults = ConvertSettings().to_dict()
    out: list[UserPreset] = []
    for el in root.findall("Preset"):
        data: dict[str, object] = {}
        for st in el.findall("Setting"):
            key, text = st.get("name", ""), (st.text or "").strip()
            if key not in types or key in EXCLUDED:
                continue
            default = defaults[key]
            try:
                if isinstance(default, bool):
                    data[key] = text.lower() in ("1", "true", "yes", "sim")
                elif isinstance(default, int):
                    data[key] = int(text)
                else:
                    data[key] = text
            except ValueError:
                continue  # keep the default for a malformed value
        out.append(UserPreset(el.get("name") or "?", el.get("description") or "", ConvertSettings.from_dict(data)))
    if not out:
        raise PresetFileError("no <Preset> elements")
    return out
