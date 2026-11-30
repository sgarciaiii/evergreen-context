# Per-machine truth: verify, do not recall

If this folder is a git repo used on more than one computer, git carries the folder and nothing else. It does not carry:

- skills installed outside the repo, in your home folder
- plugins
- anything under `~/.config/`
- sign-ins, tokens and keychain entries
- installed command-line tools

## The rule

**Never say a skill, plugin or tool is installed because a memory file or an earlier session said so.** A memory file describes the machine it was written on.

Before claiming something is present, check on the current machine:

```bash
ls ~/.claude/skills/<name> 2>/dev/null     # a skill outside the repo?
ls ~/.claude/plugins/ 2>/dev/null          # a plugin?
command -v <tool> 2>/dev/null              # a tool on the path?
```

If you cannot check it, say "I need to check" and check.

## Portable code

Anything that runs (hooks, files in `tools/`, command blocks in a skill) uses `$HOME`, `~`, `Path.home()` or a path relative to the script. Never a hardcoded home folder path. Two computers rarely share a username, and a path with one username in it silently fails on the other.

`python3 tools/check-portable-paths.py` checks this. It also runs as part of `/claude-cleaner`.

## When a shell command fails on quoting

When a command fails on quoting or wildcard expansion, do not retry the same form hoping for a different result. Switch to a short Python file operation (`Path`, `shutil`, `open()`), which sidesteps the shell's quoting rules. If the failure is a permission block, state the exact fix and why, and do not guess at another workaround.
