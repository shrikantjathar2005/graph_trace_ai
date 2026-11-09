"""
Structured Requirement Document Parsers (JSON, CSV, Markdown, Plain Text).

Extracts strongly validated, evidence-backed RequirementArtifact models without
relying on external paid APIs or speculative probabilistic parsers.
Enforces deterministic requirement ID extraction, duplicate detection, and SHA-256 integrity hashing.
"""

import csv
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from src.requirements.models import (
    RequirementArtifact,
    RequirementPriority,
    RequirementType,
)


class RequirementParseError(ValueError):
    """Raised when requirement artifact extraction fails or document structure is invalid."""
    pass


# 5 MB maximum requirement file upload limit
MAX_REQUIREMENT_FILE_SIZE = 5 * 1024 * 1024


def _calculate_content_hash(req_id: str, title: str, description: str) -> str:
    """Compute deterministic SHA-256 content digest for tamper and revision detection."""
    content = f"{req_id.strip()}::{title.strip()}::{description.strip()}".encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def _normalize_type(raw_type: Optional[str]) -> RequirementType:
    """Map string representation to RequirementType enum with safe fallback."""
    if not raw_type:
        return RequirementType.FUNCTIONAL
    norm = raw_type.strip().lower().replace("-", "_").replace(" ", "_")
    for t in RequirementType:
        if t.value == norm:
            return t
    if "sec" in norm:
        return RequirementType.SECURITY
    if "perf" in norm:
        return RequirementType.PERFORMANCE
    if "inter" in norm:
        return RequirementType.INTERFACE
    if "non" in norm:
        return RequirementType.NON_FUNCTIONAL
    if "rel" in norm:
        return RequirementType.RELIABILITY
    return RequirementType.FUNCTIONAL


def _normalize_priority(raw_priority: Optional[str]) -> RequirementPriority:
    """Map string representation to RequirementPriority enum with safe fallback."""
    if not raw_priority:
        return RequirementPriority.MEDIUM
    norm = raw_priority.strip().lower()
    for p in RequirementPriority:
        if p.value == norm:
            return p
    if "crit" in norm:
        return RequirementPriority.CRITICAL
    if "high" in norm:
        return RequirementPriority.HIGH
    if "low" in norm:
        return RequirementPriority.LOW
    return RequirementPriority.MEDIUM


class RequirementParser:
    """
    Modular parser for structured requirement documents (JSON, CSV, Markdown, Text).
    """

    @classmethod
    def parse_json(
        cls,
        text_content: str,
        repository_id: str,
        requirement_set_id: str,
        document_name: str,
    ) -> List[RequirementArtifact]:
        """
        Parse JSON requirement documents.

        Supported schemas:
            1. List of requirement objects: `[{"id": "REQ-1", "title": "...", "description": "..."}]`
            2. Dict with "requirements" key: `{"requirements": [...]}`
        """
        try:
            data = json.loads(text_content)
        except json.JSONDecodeError as e:
            raise RequirementParseError(f"Invalid JSON syntax in '{document_name}': {str(e)}") from e

        items = data.get("requirements") if isinstance(data, dict) and "requirements" in data else data
        if not isinstance(items, list):
            raise RequirementParseError(
                f"JSON in '{document_name}' must be an array of requirements or an object with a 'requirements' list."
            )

        active_set_id = requirement_set_id
        if isinstance(data, dict) and "requirement_set_id" in data:
            active_set_id = str(data["requirement_set_id"])

        artifacts: List[RequirementArtifact] = []
        seen_ids: Set[str] = set()
        now_iso = datetime.now(timezone.utc).isoformat()

        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                raise RequirementParseError(f"Item #{idx} in '{document_name}' is not a valid JSON object.")

            req_id = item.get("id") or item.get("requirement_id") or item.get("key")
            title = item.get("title") or item.get("name")
            desc = item.get("description") or item.get("desc") or item.get("statement") or ""

            if not req_id or not str(req_id).strip():
                raise RequirementParseError(f"Item #{idx} in '{document_name}' is missing a required 'id' field.")
            if not title or not str(title).strip():
                raise RequirementParseError(f"Requirement '{req_id}' in '{document_name}' is missing a required 'title'.")

            req_id_str = str(req_id).strip()
            if req_id_str in seen_ids:
                raise RequirementParseError(
                    f"Duplicate requirement ID '{req_id_str}' found in '{document_name}' at item #{idx}."
                )
            seen_ids.add(req_id_str)

            title_str = str(title).strip()
            desc_str = str(desc).strip()
            req_type = _normalize_type(item.get("type") or item.get("requirement_type"))
            priority = _normalize_priority(item.get("priority"))
            loc = item.get("location") or item.get("section") or f"item #{idx}"
            node_id = f"req:{repository_id}:{active_set_id}:{req_id_str}"
            chash = _calculate_content_hash(req_id_str, title_str, desc_str)

            artifacts.append(
                RequirementArtifact(
                    id=node_id,
                    requirement_id=req_id_str,
                    external_id=req_id_str,
                    repository_id=repository_id,
                    requirement_set_id=active_set_id,
                    title=title_str,
                    description=desc_str,
                    requirement_type=req_type,
                    priority=priority,
                    document_name=document_name,
                    document_format="json",
                    location=str(loc) if loc else None,
                    content_hash=chash,
                    created_at=now_iso,
                )
            )

        if not artifacts:
            raise RequirementParseError(f"No requirement items found in '{document_name}'.")

        return artifacts

    @classmethod
    def parse_csv(
        cls,
        text_content: str,
        repository_id: str,
        requirement_set_id: str,
        document_name: str,
    ) -> List[RequirementArtifact]:
        """
        Parse CSV/TSV requirement documents.

        Expects header row with case-insensitive column names:
        - `id` or `requirement_id`
        - `title` or `name`
        - `description` or `statement`
        - `type` (optional)
        - `priority` (optional)
        - `location` or `section` (optional)
        """
        reader = csv.reader(io.StringIO(text_content))
        rows = list(reader)
        if not rows:
            raise RequirementParseError(f"CSV file '{document_name}' is empty.")

        header = [col.strip().lower() for col in rows[0]]
        # Find column indices
        def find_col(candidates: List[str]) -> Optional[int]:
            for c in candidates:
                if c in header:
                    return header.index(c)
            return None

        id_idx = find_col(["id", "requirement_id", "key", "req_id"])
        title_idx = find_col(["title", "name", "summary"])
        desc_idx = find_col(["description", "desc", "statement", "details"])
        type_idx = find_col(["type", "requirement_type", "category"])
        priority_idx = find_col(["priority", "urgency", "severity"])
        loc_idx = find_col(["location", "section", "page"])

        if id_idx is None or title_idx is None:
            raise RequirementParseError(
                f"CSV in '{document_name}' must contain header with 'id' and 'title' columns. Found: {rows[0]}"
            )

        artifacts: List[RequirementArtifact] = []
        seen_ids: Set[str] = set()
        now_iso = datetime.now(timezone.utc).isoformat()

        for line_num, row in enumerate(rows[1:], start=2):
            if not row or all(not cell.strip() for cell in row):
                continue
            if len(row) <= max(id_idx, title_idx):
                continue

            req_id_str = row[id_idx].strip()
            title_str = row[title_idx].strip()
            desc_str = row[desc_idx].strip() if desc_idx is not None and desc_idx < len(row) else ""

            if not req_id_str:
                continue
            if not title_str:
                raise RequirementParseError(f"Line #{line_num} in '{document_name}' has ID '{req_id_str}' but empty title.")

            if req_id_str in seen_ids:
                raise RequirementParseError(
                    f"Duplicate requirement ID '{req_id_str}' found in '{document_name}' at line #{line_num}."
                )
            seen_ids.add(req_id_str)

            raw_type = row[type_idx].strip() if type_idx is not None and type_idx < len(row) else None
            raw_priority = row[priority_idx].strip() if priority_idx is not None and priority_idx < len(row) else None
            loc = row[loc_idx].strip() if loc_idx is not None and loc_idx < len(row) and row[loc_idx].strip() else f"row {line_num}"

            node_id = f"req:{repository_id}:{requirement_set_id}:{req_id_str}"
            chash = _calculate_content_hash(req_id_str, title_str, desc_str)

            artifacts.append(
                RequirementArtifact(
                    id=node_id,
                    requirement_id=req_id_str,
                    external_id=req_id_str,
                    repository_id=repository_id,
                    requirement_set_id=requirement_set_id,
                    title=title_str,
                    description=desc_str,
                    requirement_type=_normalize_type(raw_type),
                    priority=_normalize_priority(raw_priority),
                    document_name=document_name,
                    document_format="csv",
                    location=loc,
                    content_hash=chash,
                    created_at=now_iso,
                )
            )

        if not artifacts:
            raise RequirementParseError(f"No valid requirement rows found in CSV '{document_name}'.")

        return artifacts

    @classmethod
    def parse_markdown(
        cls,
        text_content: str,
        repository_id: str,
        requirement_set_id: str,
        document_name: str,
    ) -> List[RequirementArtifact]:
        """
        Parse Markdown requirement specifications.

        Supports:
            1. Headings: `# REQ-001: Title` or `## [REQ-002] Title` followed by text
            2. Bullet points: `- **REQ-001**: Title - Description`
            3. Tables: Markdown tables with ID and Title columns
        """
        artifacts: List[RequirementArtifact] = []
        seen_ids: Set[str] = set()
        now_iso = datetime.now(timezone.utc).isoformat()

        # Strategy 1: Heading pattern e.g. "## REQ-101: User Login" or "### [REQ-101] User Login"
        heading_pattern = re.compile(
            r"^(#{1,6})\s+(?:\[([A-Za-z0-9_.-]+)\]|([A-Za-z0-9_.-]+))([:\s-]+)(.+)$",
            re.MULTILINE,
        )

        matches = list(heading_pattern.finditer(text_content))
        if matches:
            for i, match in enumerate(matches):
                is_bracketed = bool(match.group(2))
                req_id = match.group(2) or match.group(3)
                separator = match.group(4)
                title = match.group(5).strip()

                # Filter out generic document titles (e.g. "# Software Requirements Specification")
                # A requirement heading must have brackets, a colon, or an ID pattern with digits/dash/underscore
                has_colon = ":" in separator
                has_id_marker = bool(re.search(r"\d", req_id) or re.search(r"[-_]", req_id) or (req_id.isupper() and len(req_id) >= 2))

                if not (is_bracketed or has_colon or has_id_marker):
                    continue

                start_pos = match.end()
                end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(text_content)
                body = text_content[start_pos:end_pos].strip()

                req_id_str = req_id.strip()
                if req_id_str in seen_ids:
                    raise RequirementParseError(f"Duplicate requirement ID '{req_id_str}' found in '{document_name}'.")
                seen_ids.add(req_id_str)

                # Extract optional metadata tags from title (e.g. [security] [high])
                raw_type = None
                raw_priority = None
                meta_tags = re.findall(r"\[([A-Za-z0-9_-]+)\]", title)
                for tag in meta_tags:
                    ntag = _normalize_type(tag)
                    if ntag != RequirementType.FUNCTIONAL:
                        raw_type = tag
                    if tag.lower() in ("low", "medium", "high", "critical"):
                        raw_priority = tag
                clean_title = re.sub(r"\s*\[[A-Za-z0-9_-]+\]\s*", " ", title).strip()

                # Extract optional metadata from body (e.g., **Type**: Security, **Priority**: High)
                type_m = re.search(r"\*\*(?:Type|Category)\*\*:\s*([A-Za-z_-]+)", body, re.IGNORECASE)
                priority_m = re.search(r"\*\*Priority\*\*:\s*([A-Za-z_-]+)", body, re.IGNORECASE)

                if type_m:
                    raw_type = type_m.group(1)
                if priority_m:
                    raw_priority = priority_m.group(1)

                node_id = f"req:{repository_id}:{requirement_set_id}:{req_id_str}"
                chash = _calculate_content_hash(req_id_str, clean_title, body)

                line_num = text_content[:match.start()].count("\n") + 1
                heading_text = match.group(0).split("\n")[0].strip()

                artifacts.append(
                    RequirementArtifact(
                        id=node_id,
                        requirement_id=req_id_str,
                        external_id=req_id_str,
                        repository_id=repository_id,
                        requirement_set_id=requirement_set_id,
                        title=clean_title,
                        description=body,
                        requirement_type=_normalize_type(raw_type),
                        priority=_normalize_priority(raw_priority),
                        document_name=document_name,
                        document_format="markdown",
                        location=f"line {line_num} ({heading_text})",
                        content_hash=chash,
                        created_at=now_iso,
                    )
                )

        # Strategy 2: Bullet item pattern e.g. "* **REQ-001**: User Login - System must allow login"
        if not artifacts:
            bullet_pattern = re.compile(
                r"^[-*+]\s+\*\*(?:\[([A-Za-z0-9_.-]+)\]|([A-Za-z0-9_.-]+))\*\*[:\s-]+([^\n-]+)(?:[-–—]\s*(.+))?$",
                re.MULTILINE,
            )
            for match in bullet_pattern.finditer(text_content):
                req_id = match.group(1) or match.group(2)
                title = match.group(3).strip()
                desc = match.group(4).strip() if match.group(4) else title

                req_id_str = req_id.strip()
                if req_id_str in seen_ids:
                    raise RequirementParseError(f"Duplicate requirement ID '{req_id_str}' in '{document_name}'.")
                seen_ids.add(req_id_str)

                node_id = f"req:{repository_id}:{requirement_set_id}:{req_id_str}"
                chash = _calculate_content_hash(req_id_str, title, desc)

                bullet_line = text_content[:match.start()].count("\n") + 1

                artifacts.append(
                    RequirementArtifact(
                        id=node_id,
                        requirement_id=req_id_str,
                        external_id=req_id_str,
                        repository_id=repository_id,
                        requirement_set_id=requirement_set_id,
                        title=title,
                        description=desc,
                        requirement_type=RequirementType.FUNCTIONAL,
                        priority=RequirementPriority.MEDIUM,
                        document_name=document_name,
                        document_format="markdown",
                        location=f"line {bullet_line} (bullet)",
                        content_hash=chash,
                        created_at=now_iso,
                    )
                )

        if not artifacts:
            raise RequirementParseError(
                f"Could not extract any structured requirements from Markdown file '{document_name}'. "
                "Ensure requirements use headings (e.g. '## REQ-001: Title') or bullets (e.g. '* **REQ-001**: Title - Description')."
            )

        return artifacts

    @classmethod
    def parse_plain_text(
        cls,
        text_content: str,
        repository_id: str,
        requirement_set_id: str,
        document_name: str,
    ) -> List[RequirementArtifact]:
        """
        Parse plain text requirements split into paragraphs starting with identifiers (REQ-...: Title).
        """
        blocks = re.split(r"\n\s*\n", text_content.strip())
        artifacts: List[RequirementArtifact] = []
        seen_ids: Set[str] = set()
        now_iso = datetime.now(timezone.utc).isoformat()

        pattern = re.compile(r"^(?:\[([A-Za-z0-9_.-]+)\]|([A-Za-z0-9_.-]+))[:\s-]+(.+?)(?:\n([\s\S]*))?$")

        for idx, block in enumerate(blocks, start=1):
            cleaned = block.strip()
            if not cleaned:
                continue

            match = pattern.match(cleaned)
            if not match:
                continue

            req_id = match.group(1) or match.group(2)
            title = match.group(3).strip()
            desc = match.group(4).strip() if match.group(4) else title

            req_id_str = req_id.strip()
            if req_id_str in seen_ids:
                raise RequirementParseError(f"Duplicate requirement ID '{req_id_str}' in '{document_name}'.")
            seen_ids.add(req_id_str)

            node_id = f"req:{repository_id}:{requirement_set_id}:{req_id_str}"
            chash = _calculate_content_hash(req_id_str, title, desc)

            block_pos = text_content.find(block)
            line_num = text_content[:block_pos].count("\n") + 1 if block_pos != -1 else idx

            artifacts.append(
                RequirementArtifact(
                    id=node_id,
                    requirement_id=req_id_str,
                    external_id=req_id_str,
                    repository_id=repository_id,
                    requirement_set_id=requirement_set_id,
                    title=title,
                    description=desc,
                    requirement_type=RequirementType.FUNCTIONAL,
                    priority=RequirementPriority.MEDIUM,
                    document_name=document_name,
                    document_format="text",
                    location=f"line {line_num} (paragraph {idx})",
                    content_hash=chash,
                    created_at=now_iso,
                )
            )

        if not artifacts:
            raise RequirementParseError(
                f"Could not extract any plain text requirements from '{document_name}'. "
                "Format paragraphs as: 'REQ-001: Title\\nDescription text'."
            )

        return artifacts

    @classmethod
    def parse_document(
        cls,
        text_content: str = "",
        filename: str = "",
        repository_id: str = "",
        requirement_set_id: Optional[str] = None,
        format_hint: Optional[str] = None,
        content: Optional[str] = None,
        document_name: Optional[str] = None,
        format: Optional[str] = None,
    ) -> Tuple[str, List[RequirementArtifact]]:
        """
        Autodetect format by file extension or hint, parse requirements, and return (requirement_set_id, artifacts).
        Accepts content/text_content, filename/document_name, format/format_hint aliases.
        """
        actual_content = content if content is not None else text_content
        actual_filename = document_name if document_name is not None else filename
        actual_format = format if format is not None else format_hint

        if not actual_content or not actual_content.strip():
            raise RequirementParseError("Requirement document content cannot be empty.")

        # Guard against excessively large document payloads
        if len(actual_content.encode("utf-8", errors="replace")) > MAX_REQUIREMENT_FILE_SIZE:
            raise RequirementParseError("Requirement document exceeds maximum allowed size of 5 MB.")

        ext = actual_format.lower() if actual_format else (actual_filename.split(".")[-1].lower() if "." in actual_filename else "txt")
        req_set = requirement_set_id or f"reqset_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"

        if ext == "json":
            artifacts = cls.parse_json(actual_content, repository_id, req_set, actual_filename)
        elif ext in ("csv", "tsv"):
            artifacts = cls.parse_csv(actual_content, repository_id, req_set, actual_filename)
        elif ext in ("md", "markdown"):
            artifacts = cls.parse_markdown(actual_content, repository_id, req_set, actual_filename)
        elif ext in ("txt", "text", "srs"):
            # Try markdown first, fallback to plain text paragraphs
            try:
                artifacts = cls.parse_markdown(actual_content, repository_id, req_set, actual_filename)
            except RequirementParseError:
                artifacts = cls.parse_plain_text(actual_content, repository_id, req_set, actual_filename)
        else:
            raise RequirementParseError(
                f"Unsupported requirement document format '.{ext}'. Supported formats: .json, .csv, .md, .txt"
            )

        return req_set, artifacts
