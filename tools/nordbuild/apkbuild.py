"""Minimal, strict APKBUILD reader for the three local package recipes.

Only plain variable assignments are evaluated. Command substitution, conditionals
and function bodies are ignored; checksum validation therefore never runs shell
code from a recipe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path

ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")
CHECKSUM_LINE = re.compile(r"^([0-9a-fA-F]{128})(\s+)(\S+)\s*$")


class RecipeError(Exception):
    pass


@dataclass
class Source:
    name: str
    url: str | None = None


@dataclass
class Checksum:
    name: str
    sha512: str


@dataclass
class Apkbuild:
    path: Path
    text: str
    variables: dict[str, str] = field(default_factory=dict)
    sources: list[Source] = field(default_factory=list)
    checksums: list[Checksum] = field(default_factory=list)
    checksum_span: tuple[int, int] | None = None

    @property
    def pkgname(self) -> str:
        return self.variables["pkgname"]

    @property
    def pkgver(self) -> str:
        return self.variables["pkgver"]

    @property
    def pkgrel(self) -> str:
        return self.variables["pkgrel"]

    @property
    def version(self) -> str:
        return f"{self.pkgver}-r{self.pkgrel}"

    def checksum_map(self) -> dict[str, str]:
        return {entry.name: entry.sha512 for entry in self.checksums}

    def source_names(self) -> list[str]:
        return [entry.name for entry in self.sources]


def _read_quoted(text: str, pos: int) -> tuple[str, int]:
    quote = text[pos]
    start = pos + 1
    index = start
    while index < len(text):
        char = text[index]
        if char == "\\" and quote == '"':
            index += 2
            continue
        if char == quote:
            return text[start:index], index + 1
        index += 1
    raise RecipeError("unterminated quoted assignment")


def _scan_assignments(text: str) -> dict[str, tuple[str, tuple[int, int]]]:
    """Return name -> (raw value, (start, end) span of value text without quotes)."""
    found: dict[str, tuple[str, tuple[int, int]]] = {}
    lines = text.splitlines(keepends=True)
    offset = 0
    for line in lines:
        match = ASSIGNMENT.match(line)
        if match:
            name = match.group(1)
            value_start = offset + match.end()
            if value_start < len(text) and text[value_start] in "\"'":
                quote = text[value_start]
                inner, end = _read_quoted(text, value_start)
                if quote == '"':
                    value = inner
                else:
                    # Single quotes: keep literal, mark as non-expandable.
                    value = inner
                found.setdefault(name, (value, (value_start + 1, end - 1)))
            else:
                end = text.find("\n", value_start)
                if end == -1:
                    end = len(text)
                raw = text[value_start:end].strip()
                raw = raw.split("#", 1)[0].strip()
                found.setdefault(name, (raw, (value_start, end)))
        offset += len(line)
    return found


def _expand(value: str, variables: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        key = match.group(1) or match.group(2)
        return variables.get(key, match.group(0))

    previous = None
    result = value
    for _ in range(8):
        if result == previous:
            break
        previous = result
        result = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)", replace, result)
    return result


def _parse_sources(raw: str) -> list[Source]:
    sources = []
    for token in raw.split():
        if "::" in token:
            name, url = token.split("::", 1)
        else:
            name, url = token, None
        if not name:
            raise RecipeError(f"empty source name in token '{token}'")
        sources.append(Source(name=name, url=url))
    return sources


def _parse_checksums(raw: str) -> list[Checksum]:
    checksums = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        match = CHECKSUM_LINE.match(stripped)
        if not match:
            raise RecipeError(f"malformed sha512sums line: {line!r}")
        checksums.append(Checksum(name=match.group(3), sha512=match.group(1).lower()))
    return checksums


def parse(path: Path) -> Apkbuild:
    text = path.read_text()
    scanned = _scan_assignments(text)
    variables: dict[str, str] = {}
    for name, (raw, _span) in scanned.items():
        variables[name] = _expand(raw, variables)
    for required in ("pkgname", "pkgver", "pkgrel"):
        if required not in variables or not variables[required]:
            raise RecipeError(f"{path}: missing {required}")
    if "source" not in variables or "sha512sums" not in variables:
        raise RecipeError(f"{path}: missing source or sha512sums")
    sources = _parse_sources(variables["source"])
    checksums = _parse_checksums(variables["sha512sums"])
    return Apkbuild(
        path=path,
        text=text,
        variables=variables,
        sources=sources,
        checksums=checksums,
        checksum_span=scanned["sha512sums"][1],
    )


def validate_structure(recipe: Apkbuild) -> list[str]:
    """Return recipe consistency problems (empty when consistent)."""
    problems: list[str] = []
    source_names = recipe.source_names()
    checksum_names = [entry.name for entry in recipe.checksums]
    if len(source_names) != len(set(source_names)):
        problems.append("duplicate source entries")
    if len(checksum_names) != len(set(checksum_names)):
        problems.append("duplicate sha512sums entries")
    missing = [name for name in source_names if name not in set(checksum_names)]
    extra = [name for name in checksum_names if name not in set(source_names)]
    if missing:
        problems.append("sources without checksum: " + ", ".join(missing))
    if extra:
        problems.append("checksum entries without source: " + ", ".join(extra))
    return problems


def replace_checksums(recipe: Apkbuild, updates: dict[str, str]) -> str:
    """Return APKBUILD text with selected checksum lines replaced in place."""
    if not updates:
        return recipe.text
    assert recipe.checksum_span is not None
    start, end = recipe.checksum_span
    inner = recipe.text[start:end]
    replaced: set[str] = set()
    new_lines = []
    for line in inner.splitlines(keepends=True):
        match = re.match(r"^([0-9a-fA-F]{128})(\s+)(\S+)(\s*)$", line)
        if match and match.group(3) in updates:
            name = match.group(3)
            line = f"{updates[name]}{match.group(2)}{name}{match.group(4)}"
            replaced.add(name)
        new_lines.append(line)
    missing = set(updates) - replaced
    if missing:
        raise RecipeError("checksum entries not found: " + ", ".join(sorted(missing)))
    return recipe.text[:start] + "".join(new_lines) + recipe.text[end:]
