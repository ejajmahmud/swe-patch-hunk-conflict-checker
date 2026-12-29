"""Core unified diff parser, drift detector, and multi-agent hunk conflict analyzer."""
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


HUNK_HEADER_RE = re.compile(
    r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@(.*)$"
)


class DiffParseError(ValueError):
    """Raised when a unified diff or target file map is malformed."""


@dataclass(frozen=True)
class Hunk:
    """Parsed unified diff hunk."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    section_header: str
    lines: Tuple[Tuple[str, str], ...]

    @property
    def old_lines(self) -> List[str]:
        return [text for tag, text in self.lines if tag in (" ", "-")]

    @property
    def new_lines(self) -> List[str]:
        return [text for tag, text in self.lines if tag in (" ", "+")]


@dataclass(frozen=True)
class FilePatch:
    """All hunks targeting a single file."""

    old_path: str
    new_path: str
    is_new_file: bool
    is_deleted_file: bool
    hunks: Tuple[Hunk, ...]

    @property
    def target_path(self) -> str:
        return self.old_path if self.is_deleted_file else self.new_path


@dataclass(frozen=True)
class HunkValidationResult:
    """Validation status for a single hunk against target file content."""

    file_path: str
    hunk_index: int
    status: str  # exact | drifted | mismatch | missing_file | out_of_bounds
    declared_old_start: int
    old_count: int
    matched_old_start: Optional[int]
    offset_delta: int
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "hunk_index": self.hunk_index,
            "status": self.status,
            "declared_old_start": self.declared_old_start,
            "old_count": self.old_count,
            "matched_old_start": self.matched_old_start,
            "offset_delta": self.offset_delta,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class PatchValidationReport:
    """Validation summary for one unified diff patch."""

    applicable: bool
    clean_exact: bool
    file_count: int
    hunk_count: int
    exact_hunks: int
    drifted_hunks: int
    conflicting_hunks: int
    results: Tuple[HunkValidationResult, ...]
    patched_files: Dict[str, str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "applicable": self.applicable,
            "clean_exact": self.clean_exact,
            "file_count": self.file_count,
            "hunk_count": self.hunk_count,
            "exact_hunks": self.exact_hunks,
            "drifted_hunks": self.drifted_hunks,
            "conflicting_hunks": self.conflicting_hunks,
            "results": [r.to_dict() for r in self.results],
        }


@dataclass(frozen=True)
class MultiAgentConflict:
    """Overlapping or invalid hunk conflict between two agent patches."""

    file_path: str
    agent_a: str
    hunk_a: int
    range_a: Tuple[int, int]
    agent_b: str
    hunk_b: int
    range_b: Tuple[int, int]
    kind: str  # overlapping_hunks | adjacent_touch
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "agent_a": self.agent_a,
            "hunk_a": self.hunk_a,
            "range_a": list(self.range_a),
            "agent_b": self.agent_b,
            "hunk_b": self.hunk_b,
            "range_b": list(self.range_b),
            "kind": self.kind,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class MultiAgentReport:
    """Combined validation and cross-agent conflict report."""

    merge_safe: bool
    agent_reports: Dict[str, PatchValidationReport]
    conflicts: Tuple[MultiAgentConflict, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "merge_safe": self.merge_safe,
            "agent_reports": {k: v.to_dict() for k, v in self.agent_reports.items()},
            "conflicts": [c.to_dict() for c in self.conflicts],
        }


def _strip_diff_prefix(raw_path: str) -> str:
    path = raw_path.strip().split("\t")[0].strip()
    if path in ("/dev/null", "dev/null"):
        return "/dev/null"
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path


def parse_unified_diff(diff_text: str) -> Tuple[FilePatch, ...]:
    """Parse a unified git diff string into FilePatch and Hunk records."""
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise DiffParseError("Unified diff input must be a non-empty string")

    raw_lines = diff_text.splitlines()
    patches: List[FilePatch] = []
    i = 0
    n = len(raw_lines)

    while i < n:
        line = raw_lines[i]
        if line.startswith("diff --git "):
            i += 1
            while i < n and not raw_lines[i].startswith("--- ") and not raw_lines[i].startswith("diff --git "):
                i += 1
            continue

        if line.startswith("--- "):
            if i + 1 >= n or not raw_lines[i + 1].startswith("+++ "):
                raise DiffParseError(f"Expected '+++' header after '---' at line {i + 1}")
            old_path = _strip_diff_prefix(line[4:])
            new_path = _strip_diff_prefix(raw_lines[i + 1][4:])
            is_new = old_path == "/dev/null"
            is_del = new_path == "/dev/null"
            if is_new and is_del:
                raise DiffParseError(f"Invalid file patch with both paths /dev/null at line {i + 1}")
            i += 2

            hunks: List[Hunk] = []
            while i < n and not raw_lines[i].startswith("--- ") and not raw_lines[i].startswith("diff --git "):
                hdr = raw_lines[i]
                if not hdr.startswith("@@"):
                    if hdr.strip() == "":
                        i += 1
                        continue
                    raise DiffParseError(f"Expected '@@' hunk header at line {i + 1}, got {hdr!r}")
                match = HUNK_HEADER_RE.match(hdr)
                if not match:
                    raise DiffParseError(f"Malformed hunk header at line {i + 1}: {hdr!r}")
                old_start = int(match.group(1))
                old_count = int(match.group(2)) if match.group(2) is not None else 1
                new_start = int(match.group(3))
                new_count = int(match.group(4)) if match.group(4) is not None else 1
                section = match.group(5).strip()
                i += 1

                hunk_lines: List[Tuple[str, str]] = []
                seen_old = 0
                seen_new = 0
                while i < n and (seen_old < old_count or seen_new < new_count):
                    hline = raw_lines[i]
                    if hline.startswith("\\ No newline at end of file"):
                        i += 1
                        continue
                    if not hline:
                        # Treat empty line inside hunk as empty context line
                        tag, text = " ", ""
                    else:
                        tag, text = hline[0], hline[1:]
                    if tag == " ":
                        seen_old += 1
                        seen_new += 1
                    elif tag == "-":
                        seen_old += 1
                    elif tag == "+":
                        seen_new += 1
                    else:
                        raise DiffParseError(f"Invalid hunk line prefix {tag!r} at line {i + 1}")
                    hunk_lines.append((tag, text))
                    i += 1

                if seen_old != old_count or seen_new != new_count:
                    raise DiffParseError(
                        f"Hunk line count mismatch for {new_path}: declared (-{old_count},+{new_count}) "
                        f"but parsed (-{seen_old},+{seen_new})"
                    )
                hunks.append(
                    Hunk(
                        old_start=old_start,
                        old_count=old_count,
                        new_start=new_start,
                        new_count=new_count,
                        section_header=section,
                        hunks_end=None,  # unused
                    )
                    if False
                    else Hunk(
                        old_start=old_start,
                        old_count=old_count,
                        new_start=new_start,
                        new_count=new_count,
                        section_header=section,
                        lines=tuple(hunk_lines),
                    )
                )

            if not hunks:
                raise DiffParseError(f"File patch for {new_path} contains no hunks")
            patches.append(
                FilePatch(
                    old_path=old_path,
                    new_path=new_path,
                    is_new_file=is_new,
                    is_deleted_file=is_del,
                    hunks=tuple(hunks),
                )
            )
        else:
            i += 1

    if not patches:
        raise DiffParseError("No file patches found in diff text")
    return tuple(patches)


def _match_at(file_lines: List[str], idx0: int, expected_old: List[str]) -> bool:
    if idx0 < 0 or idx0 + len(expected_old) > len(file_lines):
        return False
    return file_lines[idx0 : idx0 + len(expected_old)] == expected_old


def _find_drifted_index(
    file_lines: List[str],
    declared_idx0: int,
    expected_old: List[str],
    max_drift: int,
) -> Optional[int]:
    if not expected_old:
        return None
    for delta in range(1, max_drift + 1):
        for candidate in (declared_idx0 - delta, declared_idx0 + delta):
            if _match_at(file_lines, candidate, expected_old):
                return candidate
    return None


def validate_patch(
    diff_text: str,
    target_files: Dict[str, str],
    max_drift: int = 50,
    allow_drift: bool = True,
) -> PatchValidationReport:
    """Validate a unified diff patch against in-memory target files."""
    if not isinstance(target_files, dict):
        raise DiffParseError("target_files must be a dictionary mapping path -> content")
    if max_drift < 0:
        raise DiffParseError("max_drift must be >= 0")

    file_patches = parse_unified_diff(diff_text)
    results: List[HunkValidationResult] = []
    patched_files: Dict[str, str] = {}
    exact_hunks = 0
    drifted_hunks = 0
    conflicting_hunks = 0

    for fpatch in file_patches:
        tpath = fpatch.target_path
        if fpatch.is_new_file:
            if tpath in target_files:
                for h_idx, h in enumerate(fpatch.hunks):
                    conflicting_hunks += 1
                    results.append(
                        HunkValidationResult(
                            tpath, h_idx, "mismatch", h.old_start, h.old_count, None, 0,
                            f"New file '{tpath}' already exists in target workspace",
                        )
                    )
                continue
            new_content = "\n".join(hline for h in fpatch.hunks for hline in h.new_lines)
            if new_content:
                new_content += "\n"
            patched_files[tpath] = new_content
            for h_idx, h in enumerate(fpatch.hunks):
                exact_hunks += 1
                results.append(
                    HunkValidationResult(tpath, h_idx, "exact", h.old_start, h.old_count, h.old_start, 0, "New file hunk valid")
                )
            continue

        if tpath not in target_files:
            for h_idx, h in enumerate(fpatch.hunks):
                conflicting_hunks += 1
                results.append(
                    HunkValidationResult(
                        tpath, h_idx, "missing_file", h.old_start, h.old_count, None, 0,
                        f"Target file '{tpath}' not found",
                    )
                )
            continue

        orig_lines = target_files[tpath].splitlines()
        cumulative_shift = 0
        working_lines = list(orig_lines)
        file_clean = True

        for h_idx, h in enumerate(fpatch.hunks):
            expected_old = h.old_lines
            declared_idx0 = max(0, h.old_start - 1)
            if h.old_count == 0 and declared_idx0 > len(orig_lines):
                conflicting_hunks += 1
                file_clean = False
                results.append(
                    HunkValidationResult(
                        tpath, h_idx, "out_of_bounds", h.old_start, h.old_count, None, 0,
                        f"Insertion line {h.old_start} exceeds file length {len(orig_lines)}",
                    )
                )
                continue

            if _match_at(orig_lines, declared_idx0, expected_old):
                exact_hunks += 1
                results.append(
                    HunkValidationResult(
                        tpath, h_idx, "exact", h.old_start, h.old_count, h.old_start, 0,
                        "Hunk context matches declared line range",
                    )
                )
                w_idx = declared_idx0 + cumulative_shift
                working_lines[w_idx : w_idx + len(expected_old)] = h.new_lines
                cumulative_shift += len(h.new_lines) - len(expected_old)
            else:
                shifted = _find_drifted_index(orig_lines, declared_idx0, expected_old, max_drift) if allow_drift else None
                if shifted is not None:
                    matched_line = shifted + 1
                    delta = matched_line - h.old_start
                    drifted_hunks += 1
                    results.append(
                        HunkValidationResult(
                            tpath, h_idx, "drifted", h.old_start, h.old_count, matched_line, delta,
                            f"Context matched at line {matched_line} (offset {delta:+d})",
                        )
                    )
                    w_idx = shifted + cumulative_shift
                    working_lines[w_idx : w_idx + len(expected_old)] = h.new_lines
                    cumulative_shift += len(h.new_lines) - len(expected_old)
                else:
                    conflicting_hunks += 1
                    file_clean = False
                    status = "out_of_bounds" if declared_idx0 + len(expected_old) > len(orig_lines) else "mismatch"
                    actual_snippet = orig_lines[declared_idx0 : declared_idx0 + len(expected_old)]
                    results.append(
                        HunkValidationResult(
                            tpath, h_idx, status, h.old_start, h.old_count, None, 0,
                            f"Context mismatch at line {h.old_start}: expected {expected_old[:2]!r}, found {actual_snippet[:2]!r}",
                        )
                    )

        if file_clean and not fpatch.is_deleted_file:
            patched_files[tpath] = ("\n".join(working_lines) + "\n") if working_lines else ""

    applicable = conflicting_hunks == 0
    clean_exact = applicable and drifted_hunks == 0
    return PatchValidationReport(
        applicable=applicable,
        clean_exact=clean_exact,
        file_count=len(file_patches),
        hunk_count=len(results),
        exact_hunks=exact_hunks,
        drifted_hunks=drifted_hunks,
        conflicting_hunks=conflicting_hunks,
        results=tuple(results),
        patched_files=patched_files,
    )


def _hunk_interval(res: HunkValidationResult) -> Tuple[int, int]:
    start = res.matched_old_start if res.matched_old_start is not None else res.declared_old_start
    span = max(1, res.old_count)
    return (start, start + span - 1)


def check_multi_agent_patches(
    agent_patches: Dict[str, str],
    target_files: Dict[str, str],
    max_drift: int = 50,
    flag_adjacent: bool = False,
) -> MultiAgentReport:
    """Validate multiple agent patches and detect overlapping hunk intervals."""
    if not isinstance(agent_patches, dict) or not agent_patches:
        raise DiffParseError("agent_patches must be a non-empty dictionary of agent_id -> diff_text")

    agent_reports: Dict[str, PatchValidationReport] = {}
    by_file: Dict[str, List[Tuple[str, HunkValidationResult]]] = {}

    for agent_id, diff_text in agent_patches.items():
        report = validate_patch(diff_text, target_files, max_drift=max_drift, allow_drift=True)
        agent_reports[agent_id] = report
        for res in report.results:
            by_file.setdefault(res.file_path, []).append((agent_id, res))

    conflicts: List[MultiAgentConflict] = []
    for file_path, entries in sorted(by_file.items()):
        for i in range(len(entries)):
            agent_a, res_a = entries[i]
            ra = _hunk_interval(res_a)
            for j in range(i + 1, len(entries)):
                agent_b, res_b = entries[j]
                if agent_a == agent_b:
                    continue
                rb = _hunk_interval(res_b)
                overlaps = not (ra[1] < rb[0] or rb[1] < ra[0])
                adjacent = not overlaps and (ra[1] + 1 == rb[0] or rb[1] + 1 == ra[0])
                if overlaps:
                    conflicts.append(
                        MultiAgentConflict(
                            file_path=file_path,
                            agent_a=agent_a,
                            hunk_a=res_a.hunk_index,
                            range_a=ra,
                            agent_b=agent_b,
                            hunk_b=res_b.hunk_index,
                            range_b=rb,
                            kind="overlapping_hunks",
                            detail=f"Agents '{agent_a}' ({ra[0]}-{ra[1]}) and '{agent_b}' ({rb[0]}-{rb[1]}) overlap on {file_path}",
                        )
                    )
                elif flag_adjacent and adjacent:
                    conflicts.append(
                        MultiAgentConflict(
                            file_path=file_path,
                            agent_a=agent_a,
                            hunk_a=res_a.hunk_index,
                            range_a=ra,
                            agent_b=agent_b,
                            hunk_b=res_b.hunk_index,
                            range_b=rb,
                            kind="adjacent_touch",
                            detail=f"Agents '{agent_a}' ({ra[0]}-{ra[1]}) and '{agent_b}' ({rb[0]}-{rb[1]}) touch adjacent lines",
                        )
                    )

    all_applicable = all(r.applicable for r in agent_reports.values())
    merge_safe = all_applicable and not conflicts
    return MultiAgentReport(
        merge_safe=merge_safe,
        agent_reports=agent_reports,
        conflicts=tuple(conflicts),
    )
