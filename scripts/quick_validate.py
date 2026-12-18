#!/usr/bin/env python3
"""Quick validation for a DeepSeek Harness (DSH) skill folder.

Usage:
    python quick_validate.py <skill_directory>

The rules follow DSH's ``dsh-skill-filesystem`` parser:
- ``name`` and ``description`` are required, non-empty strings;
- ``name`` is kebab-case (``^[a-z0-9]+(?:-[a-z0-9]+)*$``) and matches the folder;
- optional fields are ``whenToUse``, ``metadata``, ``disable-model-invocation``
  and ``user-invocable``;
- invocation booleans accept YAML booleans and the strings true/false, yes/no,
  on/off, 1/0 (case-insensitive); any other value makes DSH drop the skill;
- legacy camelCase invocation keys (``disableModelInvocation``, ``modelInvocable``,
  ``userInvocable``) are rejected by DSH.
DSH ignores other frontmatter keys, but this validator flags them so a skill
stays portable.  DSH's model-facing catalog truncates descriptions after 500
characters by default, so longer descriptions fail validation here.
"""

import re
import sys
from pathlib import Path

import yaml

DSH_CATALOG_DESCRIPTION_LIMIT = 500

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ALLOWED_PROPERTIES = {
    "name",
    "description",
    "whenToUse",
    "metadata",
    "disable-model-invocation",
    "user-invocable",
}
LEGACY_KEYS = {
    "disableModelInvocation": "disable-model-invocation",
    "modelInvocable": "disable-model-invocation",
    "userInvocable": "user-invocable",
}
BOOL_STRINGS = {"true", "false", "yes", "no", "on", "off", "1", "0"}


def _is_dsh_bool(value) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, int) and value in (0, 1):
        return True
    if isinstance(value, str) and value.lower() in BOOL_STRINGS:
        return True
    return False


def validate_skill(skill_path):
    """Validate a DSH skill folder, returning (valid, message)."""
    skill_path = Path(skill_path)

    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        return False, "SKILL.md not found"

    content = skill_md.read_text(encoding="utf-8")
    match = re.match(r"^\ufeff?---\r?\n(.*?)\r?\n---(?:\r?\n|$)", content, re.DOTALL)
    if not match:
        return False, "No valid YAML frontmatter found (expected leading '---' block)"

    try:
        frontmatter = yaml.safe_load(match.group(1))
        if not isinstance(frontmatter, dict):
            return False, "Frontmatter must be a YAML dictionary"
    except yaml.YAMLError as exc:
        return False, f"Invalid YAML in frontmatter: {exc}"

    for legacy, canonical in LEGACY_KEYS.items():
        if legacy in frontmatter:
            return False, (
                f"Unsupported legacy field '{legacy}'; DSH rejects it. Use '{canonical}' instead."
            )

    unexpected = set(frontmatter) - ALLOWED_PROPERTIES
    if unexpected:
        return False, (
            f"Unexpected key(s) in SKILL.md frontmatter: {', '.join(sorted(map(str, unexpected)))}. "
            f"DSH reads only: {', '.join(sorted(ALLOWED_PROPERTIES))}. "
            "Move extra information into metadata or keep it in body text."
        )

    if "name" not in frontmatter:
        return False, "Missing 'name' in frontmatter"
    if "description" not in frontmatter:
        return False, "Missing 'description' in frontmatter"

    name = frontmatter.get("name")
    if not isinstance(name, str) or not name.strip():
        return False, f"Name must be a non-empty string, got {type(name).__name__}"
    name = name.strip()
    if not NAME_RE.fullmatch(name):
        return False, (
            f"Name '{name}' should be kebab-case (lowercase letters, digits, and single hyphens only)"
        )
    if skill_path.is_dir() and skill_path.resolve().name != name:
        return False, (
            f"Folder name '{skill_path.resolve().name}' does not match skill name '{name}'. "
            "DSH discovers <root>/<name>/SKILL.md; keep the folder and frontmatter name identical."
        )

    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        return False, f"Description must be a non-empty string, got {type(description).__name__}"
    normalized = re.sub(r"\s+", " ", description).strip()
    if len(normalized) > DSH_CATALOG_DESCRIPTION_LIMIT:
        return False, (
            f"Description is too long ({len(normalized)} characters). DSH's catalog truncates at "
            f"{DSH_CATALOG_DESCRIPTION_LIMIT} characters by default; keep it under that limit."
        )

    if "whenToUse" in frontmatter:
        when_to_use = frontmatter.get("whenToUse")
        if not isinstance(when_to_use, str) or not when_to_use.strip():
            return False, "whenToUse must be a non-empty string when present"

    if "metadata" in frontmatter and not isinstance(frontmatter.get("metadata"), dict):
        return False, "metadata must be a YAML mapping when present (DSH ignores non-mapping values)"

    for key in ("disable-model-invocation", "user-invocable"):
        if key in frontmatter and not _is_dsh_bool(frontmatter[key]):
            return False, (
                f"'{key}' must be a boolean (true/false, yes/no, on/off, 1/0); "
                f"got {frontmatter[key]!r}. DSH drops the whole skill for invalid invocation values."
            )

    return True, "Skill is valid for DSH!"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python quick_validate.py <skill_directory>")
        sys.exit(1)

    valid, message = validate_skill(sys.argv[1])
    print(message)
    sys.exit(0 if valid else 1)
