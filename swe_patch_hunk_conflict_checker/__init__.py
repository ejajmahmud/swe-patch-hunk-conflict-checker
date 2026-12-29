"""Unified diff validator and multi-agent hunk conflict detector."""
from .core import (
    DiffParseError,
    FilePatch,
    Hunk,
    HunkValidationResult,
    MultiAgentConflict,
    MultiAgentReport,
    PatchValidationReport,
    check_multi_agent_patches,
    parse_unified_diff,
    validate_patch,
)

__version__ = "0.1.0"
__all__ = [
    "DiffParseError",
    "FilePatch",
    "Hunk",
    "HunkValidationResult",
    "MultiAgentConflict",
    "MultiAgentReport",
    "PatchValidationReport",
    "check_multi_agent_patches",
    "parse_unified_diff",
    "validate_patch",
]
