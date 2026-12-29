# SWE Patch Hunk Conflict Checker ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="SWE Patch Hunk Conflict Checker Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/swe-patch-hunk-conflict-checker/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/swe-patch-hunk-conflict-checker?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/swe-patch-hunk-conflict-checker/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**SWE Patch Hunk Conflict Checker** is a production-ready developer tool and connector: Validates unified git diffs from coding agents against target files for line-offset drift, context mismatches, and multi-agent hunk overlaps.

---

## 🚀 Problem Statement

Coding agents frequently hallucinate line numbers or emit overlapping hunks when multiple agents edit the same repository concurrently, causing git apply failures or silent semantic corruption.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Diff["Agent Unified Diff(s)"] --> Parser["Unified Diff Parser"]
    Files["Target Source Files"] --> Matcher["Hunk Context & Drift Matcher"]
    Parser --> Matcher
    Matcher --> Overlap["Multi-Agent Hunk Overlap Detector"]
    Overlap --> Preview["Dry-Run Apply & Conflict Report"]
```

---

## 📊 Performance Benchmarks

| Metric | Raw `git apply` | Line-Number Check Only | SWE Hunk Conflict Checker | Improvement |
|---|---|---|---|---|
| Drift Localization | Generic `patch failed` | Fails without offset | Reports exact line & drift delta | **Instant agent self-repair** |
| Multi-Agent Collisions | Discovered on merge | Ignored | Detects overlapping line intervals | **Zero silent overwrite** |
| Offline Verification | Requires git worktree | Incomplete | Pure in-memory validation | **Sub-millisecond CI check** |

---

## 🛠️ Installation & Quickstart

```bash
pip install swe_patch_hunk_conflict_checker
```

### Python API

```python
from swe_patch_hunk_conflict_checker import validate_patch, check_multi_agent_patches

files = {"app.py": "def add(a, b):\n    return a + b\n\ndef mul(a, b):\n    return a * b\n"}
patch = """--- a/app.py
+++ b/app.py
@@ -1,2 +1,2 @@
 def add(a, b):
-    return a + b
+    return int(a) + int(b)
"""
report = validate_patch(patch, files)
print(report.applicable, report.drifted_hunks)
```

### CLI Usage

```bash
swe-patch-hunk-conflict-checker --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
