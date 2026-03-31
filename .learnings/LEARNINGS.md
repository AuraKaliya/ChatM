## [LRN-20260331-001] correction

**Logged**: 2026-03-31T10:28:00+08:00
**Priority**: medium
**Status**: pending
**Area**: config

### Summary
Project-level launch scripts should stay environment-agnostic and not hardcode a specific local Python version unless the project explicitly requires it.

### Details
While configuring this repository on one machine, the launcher was temporarily changed to prefer a local Python 3.14 installation. The user clarified that `start_chat_simulator.bat` is intended as a general one-click startup script for different users with different environments, and only the current machine happens to use Python 3.14.

### Suggested Action
Keep the launcher generic: prefer `.venv` first, then fall back to broadly available commands such as `python` or `py -3`.

### Metadata
- Source: user_feedback
- Related Files: start_chat_simulator.bat
- Tags: portability, launcher, python

---
