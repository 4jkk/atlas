"""Discover the Atlas skills shipped in the checkout."""
import re
from dataclasses import dataclass
from pathlib import Path

import yaml


SKILLS_DIRECTORY = Path(__file__).resolve().parents[2] / "skills"
REVIEW_REQUEST = re.compile(r"\breview\b.*\b(code|diff|changes?|patch|repository|repo|commit)\b", re.I)


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    instructions: str


def load_skills(directory: Path = SKILLS_DIRECTORY) -> dict[str, Skill]:
    skills = {}
    for path in sorted(directory.glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            raise ValueError(f"Missing skill metadata in {path.parent.name}.")
        header, separator, instructions = text[4:].partition("\n---\n")
        if not separator or not instructions.strip():
            raise ValueError(f"Missing skill instructions in {path.parent.name}.")
        metadata = yaml.safe_load(header)
        if not isinstance(metadata, dict) or metadata.get("name") != path.parent.name:
            raise ValueError(f"Skill name must match its directory: {path.parent.name}.")
        description = metadata.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"Missing skill description in {path.parent.name}.")
        skill = Skill(metadata["name"], description.strip(), instructions.strip())
        skills[skill.name] = skill
    return skills
