# Tool Guidance (Dory2.0-4B Local Execution)

- **Inspect before editing**: list files or read the target file before modifying it.
- **Prefer targeted edits**: use `edit_file` for small bug fixes instead of rewriting entire files; use `write_file` when creating a new file or refactoring a compact single module.
- **Keep tool calls concise**: do not paste huge unused code dumps in thoughts; emit focused file updates one logical module at a time.
- **Leverage helper scripts**: use `run_command` to invoke `python3 scripts/scaffold_game.py`, `python3 scripts/palette_tool.py`, `python3 scripts/sprite_gen.py`, and `python3 scripts/check_game.py` rather than hand-checking syntax or writing base64 PNGs.
- **Verify iteratively**: after writing game files, run `python3 scripts/check_game.py .`. If it reports errors, read the cited line, patch surgically, and re-run.
- **Stay strictly inside the task workspace**: write game files in the current workspace directory only.
