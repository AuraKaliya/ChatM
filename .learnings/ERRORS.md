## [ERR-20260331-001] python314-ensurepip-in-sandbox

**Logged**: 2026-03-31T10:16:00+08:00
**Priority**: high
**Status**: pending
**Area**: infra

### Summary
Creating a Python 3.14 virtual environment failed because `ensurepip` could not write to the user temp directory under sandbox restrictions.

### Error
```text
PermissionError: [Errno 13] Permission denied: 'C:\\Users\\75601\\AppData\\Local\\Temp\\tmppgm6zgwi\\pip-25.3-py3-none-any.whl'
PermissionError: [WinError 5] 拒绝访问。: 'C:\\Users\\75601\\AppData\\Local\\Temp\\tmppgm6zgwi'
```

### Context
- Command attempted: `python.exe -m venv .venv`
- Follow-up command: `python.exe -m ensurepip --upgrade --default-pip`
- Python version: `3.14.3`
- Environment: Codex workspace sandbox on Windows

### Suggested Fix
Retry `venv` or `ensurepip` with escalated permissions when the temp directory is outside writable sandbox roots.

### Metadata
- Reproducible: yes
- Related Files: pyproject.toml

---
