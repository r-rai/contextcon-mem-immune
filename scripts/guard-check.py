#!/usr/bin/env python3
"""Shared deterministic 0-token PreToolUse guard for Claude Code and Google Antigravity."""

import json
import os
import pathlib
import re
import sys

ALLOWED_ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
ENV_READ_CMDS = {
    "cat",
    "head",
    "tail",
    "less",
    "more",
    "grep",
    "egrep",
    "fgrep",
    "rg",
    "awk",
    "sed",
    "strings",
    "base64",
    "xxd",
    "od",
    "hexdump",
    "source",
    ".",
}


def is_protected_env_path(path_str: str) -> bool:
    if not path_str:
        return False
    cleaned = path_str.strip().strip("\"'`")
    base = os.path.basename(cleaned)
    if base in ALLOWED_ENV_TEMPLATES:
        return False
    return base == ".env" or base.startswith(".env.")


# Edit "find" arguments must already exist in the file, so scanning them only blocks the cleanup of a
# flagged line. Replacement/new text is still scanned. Claude Edit/MultiEdit: old_string; Antigravity edit_file: Target.
SECRET_SCAN_SKIP_KEYS = {"old_string", "Target"}

# Commands that execute a quoted string as code: quoted text is re-checked for these.
SHELL_EXEC_RE = re.compile(
    r"(?:^|[\s;&|(`'\"])(?:\S*/)?(?:(?:ba|z|da|k)?sh\s+-[A-Za-z]*c|eval|ssh|python[0-9.]*\s+-[A-Za-z]*c|node\s+-[A-Za-z]*e)\b"
)


def iter_strings(obj, skip_keys=frozenset()):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in skip_keys:
                continue
            yield from iter_strings(v, skip_keys)
    elif isinstance(obj, list):
        for item in obj:
            yield from iter_strings(item, skip_keys)


def _is_file_writer_heredoc_line(line: str) -> bool:
    """Return True only when the heredoc on `line` feeds `cat >` / `cat >>` / `tee` (not bash/sh/python/ssh or pipes)."""
    for seg in re.split(r"(?:&&|\|\||;)", line):
        if not re.search(r"(?<!<)<<(?!<)", seg):
            continue
        if "|" in seg:
            return False
        seg_no_heredoc = re.sub(
            r"(?<!<)<<(?!<)-?\s*(['\"]?)[A-Za-z_][A-Za-z0-9_]*\1", "", seg
        )
        tokens = re.findall(r"""[^\s"'`<>]+|"[^"]*"|'[^']*'""", seg_no_heredoc.strip())
        idx = 0
        while idx < len(tokens) and (
            "=" in tokens[idx] or tokens[idx] in {"env", "command", "builtin"}
        ):
            idx += 1
        if idx >= len(tokens):
            return False
        prog = os.path.basename(tokens[idx].strip("\"'"))
        if prog == "tee":
            return True
        # `git commit -m "$(cat <<'EOF' ... EOF)"`: the body is an argument string, not code,
        # unless the surrounding line hands it to a shell (`bash -c "$(cat <<EOF`, `eval`, ...).
        if re.search(r"\$\(\s*cat\s+(?<!<)<<(?!<)", seg) and not SHELL_EXEC_RE.search(
            line
        ):
            return True
        return bool(
            prog == "cat"
            and re.search(r"(?:^|\s)(?:1?>{1,2})\s*[^\s;&|]+", seg_no_heredoc)
        )
    return False


def strip_file_writer_heredocs(cmd: str) -> str:
    """Strip heredoc bodies ONLY for file writers (`cat >`, `cat >>`, `tee`).

    Also strips `$(cat <<EOF ... EOF)` bodies used as arguments (`git commit -m "$(cat <<'EOF' ...`).
    Heredoc bodies fed to interpreters/shells (`bash`, `sh`, `python`, `ssh`, or pipes)
    are kept so dangerous commands inside them are still blocked, and check_command re-checks the
    unstripped command whenever a shell/interpreter exec (`bash -c`, `eval`, `ssh`, ...) appears.
    Known limitation: `cat > x.sh <<EOF ... EOF; bash x.sh` still runs unchecked commands.
    """
    lines = cmd.splitlines()
    out = []
    delim = None
    strip_tabs = False
    skipping = False
    for line in lines:
        if skipping:
            candidate = line.lstrip("\t") if strip_tabs else line
            if candidate == delim:
                skipping = False
                delim = None
                out.append(line)
            continue
        out.append(line)
        m = re.search(r"(?<!<)<<(?!<)(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2", line)
        if m and _is_file_writer_heredoc_line(line):
            strip_tabs = m.group(1) == "-"
            delim = m.group(3)
            skipping = True
    return "\n".join(out)


MSG_FORCE = "BLOCKED: Destructive git command disabled during hackathon sprints. Commit or stash safely instead."
MSG_RM = "BLOCKED: Recursive delete of / or home directory."
MSG_HOOKS = "BLOCKED: Bypassing .githooks/pre-commit (--no-verify / core.hooksPath) is disabled. Fix the gate failure or log out-of-lock issues in docs/HANDOFF.md."

# Checked per command segment (split on newlines, ;, &&, ||, |, &, $( and backticks) so a flag
# in a later command (`git push && jest --forceExit`, `git commit ...\ngit log -n 5`) never matches.
_GIT_PREFIX = r"\bgit(?:\s+-[Cc]\s+\S+)*\s+"
SEGMENT_RULES = [
    (
        re.compile(
            _GIT_PREFIX
            + r"(?:push\b.*?(?:\s--force\b|\s-[A-Za-z]*f[A-Za-z]*(?=\s|$)|\s\+[A-Za-z0-9_./-]+)|reset\s+--hard\s+origin\b)",
            re.IGNORECASE,
        ),
        MSG_FORCE,
    ),
    (
        re.compile(
            r"\brm\s+(-[A-Za-z]*[rR][A-Za-z]*\s+|--recursive\s+)+(/|/\*|~|~/|\$HOME/?|\$\{HOME\}/?)(\s|\)|$)"
        ),
        MSG_RM,
    ),
    (
        re.compile(
            _GIT_PREFIX
            + r"commit\b.*?(?:\s--no-verify\b|\s-[A-Za-z]*n[A-Za-z]*(?=\s|$))"
        ),
        MSG_HOOKS,
    ),
]


def _unquote(cmd: str) -> str:
    """Drop multi-word quoted strings (commit messages, echo text); unwrap single-word ones (`"--force"`)."""

    def repl(m):
        s = m.group(0)
        return '""' if re.search(r"\s", s) else s[1:-1]

    return re.sub(r'"(?:\\.|[^"\\])*"|\'[^\']*\'', repl, cmd)


def _check_segments(text: str):
    for seg in re.split(r"\n|&&|\|\||[;&|`]|\$\(", text):
        seg = seg.strip()
        for rx, msg in SEGMENT_RULES:
            if rx.search(seg):
                return msg
    return None


def check_command(cmd: str):
    if not cmd:
        return None
    raw = cmd
    cmd = strip_file_writer_heredocs(cmd)
    cmd_unquoted = _unquote(cmd)

    # 1-3. Force push / hard reset to remote, recursive delete of / or home, commit hook bypass.
    # Quoted and heredoc text is data (commit messages naming `--force`) unless a shell/interpreter
    # executes it: then the ORIGINAL command (heredoc bodies included) is re-checked, which also covers
    # `x="$(cat <<EOF ... EOF)"; bash -c "$x"`.
    err = _check_segments(cmd_unquoted)
    if not err and SHELL_EXEC_RE.search(cmd):
        err = _check_segments(re.sub(r"[\"']", " ", raw))
    if err:
        return err

    # 3b. Repointing core.hooksPath away from .githooks
    if re.search(
        r"\bgit\s+(-c\s+core\.hooksPath=|config\s+(--local\s+|--global\s+)?core\.hooksPath\s+(?!\.githooks(\s|\"|'|;|&|\||$)))",
        cmd_unquoted,
    ):
        return MSG_HOOKS

    # 4. Reading .env secrets via shell utilities or input redirection
    for seg in re.split(r"[;&|]+|\$\(|\n", cmd):
        tokens = re.findall(r"""[^\s"'`<>]+|"[^"]*"|'[^']*'""", seg.strip())
        if not tokens:
            continue
        # Strip leading env assignments or sudo/env wrappers
        idx = 0
        while idx < len(tokens) and (
            "=" in tokens[idx] or tokens[idx] in {"env", "command", "builtin"}
        ):
            idx += 1
        if idx < len(tokens):
            prog = os.path.basename(tokens[idx].strip("\"'"))
            if prog == "rm" or (
                prog == "git"
                and idx + 1 < len(tokens)
                and tokens[idx + 1].strip("\"'") == "rm"
            ):
                for tok in tokens[idx + 1 :]:
                    cleaned = tok.strip("\"'")
                    if (
                        cleaned == ".githooks"
                        or cleaned.startswith(".githooks/")
                        or "/.githooks/" in cleaned
                        or cleaned.endswith("/.githooks")
                    ):
                        return "BLOCKED: Deleting .githooks/ hooks is disabled. Fix the gate failure instead of removing hooks."
            if prog in ENV_READ_CMDS:
                for tok in tokens[idx + 1 :]:
                    if is_protected_env_path(tok):
                        return "BLOCKED: Reading .env secrets via shell commands is disabled. Check .env.example for variable names."
        # Also catch `< .env` redirection
        for m in re.finditer(r"<\s*([^\s;&|\"']+|\"[^\"]+\"|'[^']+')", seg):
            if is_protected_env_path(m.group(1)):
                return (
                    "BLOCKED: Redirecting .env files into shell commands is disabled."
                )

    return None


def emit(mode: str, decision: str, reason: str = ""):
    if mode == "agy":
        out = {"decision": decision}
        if reason:
            out["reason"] = reason
        sys.stdout.write(json.dumps(out) + "\n")
        sys.exit(0)
    else:
        if decision == "deny":
            sys.stderr.write(reason + "\n")
            sys.exit(2)
        sys.exit(0)


def main():
    mode = "claude"
    if len(sys.argv) >= 3 and sys.argv[1] == "--mode":
        mode = sys.argv[2]

    root = pathlib.Path(
        os.environ.get("PROJECT_ROOT") or pathlib.Path(__file__).resolve().parent.parent
    )
    patterns_file = root / "scripts" / "secret-patterns.txt"
    raw = sys.stdin.read()

    if not patterns_file.is_file():
        emit(
            mode,
            "deny",
            f"BLOCKED: {patterns_file} is missing, so the secret guard cannot run. Restore it from the kit.",
        )

    patterns = [
        re.compile(line.strip().replace("[:space:]", r" \t\r\n"), re.MULTILINE)
        for line in patterns_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        data = {}

    # 1. Secret check: scope to tool arguments when present (`tool_input` / `toolCall`), minus edit "find" keys;
    # fall back to raw payload + decoded JSON only for non-envelope payloads.
    haystacks = []
    has_envelope = False
    if isinstance(data, dict):
        tool_input = data.get("tool_input")
        if isinstance(tool_input, dict):
            has_envelope = True
            haystacks.extend(iter_strings(tool_input, SECRET_SCAN_SKIP_KEYS))
        tool_call = data.get("toolCall")
        if isinstance(tool_call, dict):
            has_envelope = True
            tc_args = tool_call.get("args")
            haystacks.extend(
                iter_strings(
                    tc_args if isinstance(tc_args, dict) else tool_call,
                    SECRET_SCAN_SKIP_KEYS,
                )
            )
    if not has_envelope:
        haystacks = [raw] + list(iter_strings(data))

    for pat in patterns:
        if any(pat.search(h) for h in haystacks):
            emit(
                mode,
                "deny",
                "BLOCKED: Potential hardcoded API key or secret detected. Use .env and reference environment variables.",
            )

    # 2. Extract tool metadata for Claude vs Antigravity
    cmd = ""
    target_path = ""
    bypass_sandbox = False

    if isinstance(data, dict):
        # Claude Code payload
        tool_input = data.get("tool_input")
        if isinstance(tool_input, dict):
            cmd = tool_input.get("command", "") or ""
            target_path = (
                tool_input.get("file_path", "") or tool_input.get("path", "") or ""
            )

        # Antigravity payload
        tool_call = data.get("toolCall")
        if isinstance(tool_call, dict):
            args = tool_call.get("args")
            if isinstance(args, dict):
                cmd = cmd or args.get("CommandLine", "") or ""
                target_path = target_path or args.get("Path", "") or ""
                bypass_sandbox = bool(args.get("BypassSandbox", False))

    if is_protected_env_path(target_path):
        emit(
            mode,
            "deny",
            "BLOCKED: Direct agent access to .env files is disabled. Reference variable names from .env.example.",
        )

    cmd_err = check_command(cmd)
    if cmd_err:
        emit(mode, "deny", cmd_err)

    if mode == "agy" and bypass_sandbox:
        emit(mode, "ask", "Command requests unsandboxed execution.")

    emit(mode, "allow")


if __name__ == "__main__":
    main()
