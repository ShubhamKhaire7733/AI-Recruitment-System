import argparse
import json
import re
import sys
from pathlib import Path

import spacy
from spacy.language import Language


def load_spacy_model(model_name: str = "en_core_web_sm") -> Language:
    try:
        return spacy.load(model_name)
    except OSError as exc:  # pragma: no cover - user needs to install model
        raise RuntimeError(
            f"SpaCy model '{model_name}' is not installed. "
            "Install it with: python -m spacy download en_core_web_sm"
        ) from exc


def extract_text_from_docx(path: Path) -> str:
    try:
        from docx import Document  # type: ignore
    except ImportError as exc:  # pragma: no cover - dependency missing
        raise RuntimeError(
            "Missing dependency 'python-docx'. Install it with: pip install python-docx"
        ) from exc

    document = Document(path)
    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    return "\n".join(paragraphs)


def extract_text_from_pdf(path: Path) -> str:
    try:
        from PyPDF2 import PdfReader  # type: ignore
    except ImportError as exc:  # pragma: no cover - dependency missing
        raise RuntimeError(
            "Missing dependency 'PyPDF2'. Install it with: pip install PyPDF2"
        ) from exc

    reader = PdfReader(str(path))
    text_parts = []
    for page in reader.pages:
        page_text = page.extract_text() or ""
        if page_text:
            text_parts.append(page_text)
    return "\n".join(text_parts)


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return extract_text_from_docx(path)
    if suffix == ".pdf":
        return extract_text_from_pdf(path)
    raise ValueError("Unsupported file format. Only .docx and .pdf are supported.")


def analyze_text(text: str, nlp: Language) -> dict:
    doc = nlp(text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    section_aliases = {
        "experience": {
            "experience",
            "work experience",
            "professional experience",
            "employment history",
            "career experience",
            "internship experience",
        },
        "skills": {
            "skills",
            "technical skills",
            "technical proficiencies",
            "skill set",
            "core competencies",
            "technologies",
            "tools",
        },
        "projects": {
            "projects",
            "professional projects",
            "academic projects",
            "personal projects",
            "notable projects",
        },
        "education": {
            "education",
            "academic background",
            "academic qualifications",
            "qualifications",
            "academics",
            "education and certifications",
        },
    }

    def normalize_heading(text_line: str) -> str:
        return re.sub(r"[^a-z0-9\s]", "", text_line.lower()).strip()

    def match_section(text_line: str) -> str | None:
        normalized = normalize_heading(text_line)
        for section, aliases in section_aliases.items():
            for alias in aliases:
                if normalized == alias or normalized.startswith(alias):
                    return section
        return None

    sections: dict[str, list[str]] = {key: [] for key in section_aliases}
    current_section: str | None = None
    for line in lines:
        section_match = match_section(line)
        if section_match:
            current_section = section_match
            continue
        if current_section:
            sections[current_section].append(line)

    experience_keywords = {"experience", "worked", "project", "intern", "internship", "role", "employment", "career", "trainee"}
    ignore_contact_keywords = {"linkedin", "github", "gmail", "email", "phone", "contact", "http", "https", "www", "envelope"}
    experience = []
    for line in lines:
        lower_line = line.lower()
        if any(keyword in lower_line for keyword in experience_keywords) and not any(
            ignore in lower_line for ignore in ignore_contact_keywords
        ):
            experience.append(line)
    for sent in doc.sents:
        text_sent = sent.text.strip()
        lower_sent = text_sent.lower()
        if text_sent and any(keyword in lower_sent for keyword in experience_keywords) and not any(
            ignore in lower_sent for ignore in ignore_contact_keywords
        ):
            experience.append(text_sent)

    education_keywords = {"education", "university", "college", "bachelor", "master", "degree", "certification", "school"}
    education = [
        line
        for line in lines
        if any(keyword in line.lower() for keyword in education_keywords)
    ]

    skills_keywords = {"skill", "skills", "technical", "technology", "technologies", "tools", "stack", "proficiencies"}
    skills = []
    for line in lines:
        lower_line = line.lower()
        if any(keyword in lower_line for keyword in skills_keywords):
            if ":" in line:
                _, value = line.split(":", 1)
                skills.extend([item.strip() for item in value.split(",") if item.strip()])
            else:
                skills.append(line)
    if not skills:
        skills = [
            token.lemma_
            for token in doc
            if token.is_alpha and token.ent_type_ in {"LANGUAGE"} and token.lemma_.isalpha()
        ]

    projects_keywords = {"project", "projects", "developed", "built", "designed", "implemented", "deployed"}
    projects = [
        line
        for line in lines
        if any(keyword in line.lower() for keyword in projects_keywords)
    ]

    # Deduplicate while preserving order
    def deduplicate(items: list[str]) -> list[str]:
        seen = set()
        result = []
        for item in items:
            normalized = item.lower()
            if normalized not in seen:
                seen.add(normalized)
                result.append(item)
        return result

    experience = deduplicate(experience)
    education = deduplicate(education)
    skills = deduplicate(skills)
    projects = deduplicate(projects)

    experience_section = deduplicate(sections["experience"])
    skills_section = deduplicate(sections["skills"])
    projects_section = deduplicate(sections["projects"])
    education_section = deduplicate(sections["education"])

    if experience_section:
        experience = experience_section
    if skills_section:
        skills = skills_section
    if projects_section:
        projects = projects_section
    if education_section:
        education = education_section

    def clean_entry(item: str) -> str:
        return (
            item.replace("\\n", "\n")
            .replace("\n", " ")
            .replace("\u2022", "- ")
            .replace("\u25cf", "- ")
            .replace("\u25a0", "- ")
            .replace("\u25b6", "- ")
            .replace("\u25e6", "- ")
            .strip()
        )

    return {
        "experience": [clean_entry(item) for item in experience if clean_entry(item)],
        "skills": [clean_entry(item) for item in skills if clean_entry(item)],
        "projects": [clean_entry(item) for item in projects if clean_entry(item)],
        "education": [clean_entry(item) for item in education if clean_entry(item)],
    }


def build_output(path: Path, analysis: dict) -> dict:
    return {
        "file": str(path.resolve()),
        **analysis,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Parse resume files with SpaCy and output JSON insights.")
    parser.add_argument("resume_path", type=str, help="Path to the resume file (.docx or .pdf)")
    parser.add_argument(
        "--model",
        type=str,
        default="en_core_web_sm",
        help="SpaCy model to load (default: en_core_web_sm)",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        help="Number of spaces for JSON indentation (default: 2, set 0 for compact output)",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    resume_path = Path(args.resume_path)

    if not resume_path.exists():
        print(json.dumps({"error": f"File not found: {resume_path}"}), file=sys.stderr)
        return 1

    try:
        text = extract_text(resume_path)
    except Exception as exc:  # pragma: no cover - runtime error reporting
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1

    if not text.strip():
        print(json.dumps({"error": "No text could be extracted from the file."}), file=sys.stderr)
        return 1

    try:
        nlp = load_spacy_model(args.model)
    except RuntimeError as exc:  # pragma: no cover
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1

    analysis = analyze_text(text, nlp)
    output = build_output(resume_path, analysis)

    indent = args.indent if args.indent > 0 else None
    print(json.dumps(output, indent=indent, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))


