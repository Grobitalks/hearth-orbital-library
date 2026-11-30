# Archive

`make_decisions.py`: until 2026-11-30 the build ran it first, and it wrote `decisions.json` from its put(...) calls and
MAIN_IN / MAIN_OUT / NONFICTION lists. Since L3, `pipeline/decisions.json` is the single source of truth (edited by hand
or by the Hearth Control Room), and the build reads it as it is. This copy is kept for its history and comments; editing
it changes nothing.
