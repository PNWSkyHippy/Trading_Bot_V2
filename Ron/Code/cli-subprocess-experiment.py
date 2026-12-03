#!/usr/bin/env python3
"""
cli-subprocess-experiment.py -- ask a subscription-billed coding CLI from Python.

Instead of calling a model API with a key, this script shells out to a coding
CLI you already have installed and signed in to: Claude Code (`claude`) or
the Codex CLI (`codex`). The model runs under your subscription, so no API
tokens are burned. Both CLIs are called asynchronously, at the same time,
with asyncio.

REQUIREMENTS
    Claude Code CLI (`claude`) and/or the Codex CLI (`codex`), installed
    and signed in. The script checks for them and skips any that are missing.

RUN
    python cli-subprocess-experiment.py
    python cli-subprocess-experiment.py --cli claude
    python cli-subprocess-experiment.py --cli codex
    python cli-subprocess-experiment.py --prompt "In one sentence, what is a REST API?"
    python cli-subprocess-experiment.py --timeout 120
    python cli-subprocess-experiment.py --cli codex --codex-model gpt-6.1-sol

HOW IT WORKS
    - claude:  claude -p "<prompt>" --output-format json --max-turns 5
               The answer is the "result" field of the JSON object.
    - codex:   codex exec --skip-git-repo-check --sandbox read-only -o <file> "<prompt>"
               The answer is written to the file (and printed to stdout).
               Add -m <model> with --codex-model to override the model.
    - Both are started with asyncio.create_subprocess_exec and run at the
      same time. stdin is DEVNULL so neither CLI waits on terminal input
      (codex is known to hang waiting for stdin EOF otherwise).
    - A timeout kills a run that takes too long (default 300 seconds).

NOTES
    - The prompts here are plain Q&A, so no file edits or approvals are
      needed. Codex runs in its read-only sandbox; nothing is changed.
    - Check the answer, not just the exit code: a CLI can exit 0 on a run
      that did not do the task.
    - Optional speedup for claude: add --bare to skip loading hooks, skills,
      MCP servers, and CLAUDE.md. It is left out here so the command works
      on older CLI versions too.
    - Windows note: if a CLI is installed as a .cmd shim (common for
      npm installs), Windows cannot launch it directly, and you get
      FileNotFoundError [WinError 2]. The script detects that and routes
      it through cmd /c. Keep prompts free of cmd special characters
      (&, |, <, >, ^, %) when running through cmd /c.
    - If Codex fails with "model_not_found" / "not supported when using
      Codex with a ChatGPT account", the model it asked for was retired
      for ChatGPT sign-in, or the CLI is too old. Check `codex --version`
      (0.159.0 or newer serves current models) and the `model = ` line in
      ~/.codex/config.toml, or pass --codex-model with a current model.
    - These CLIs are built for a human driving them. They are great for
      one-off utilities like this; they are the wrong tool for a 24/7
      loop such as a trading bot, where the API is the right route.
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time

DEFAULT_PROMPT = "In one sentence, what is a REST API?"
DEFAULT_TIMEOUT = 300


def cli_available(name):
    return shutil.which(name) is not None


def _windows_launch_prefix(cmd):
    """Return ["cmd", "/c"] on Windows when the program is a .cmd/.bat shim.

    On Windows, npm-style CLIs are often installed as `name.cmd` shims.
    shutil.which finds them, but CreateProcess cannot start a .cmd/.bat
    file directly, so spawning it raises FileNotFoundError [WinError 2].
    Routing it through cmd.exe fixes it. Real .exe files need no prefix.
    """
    if os.name != "nt":
        return []
    resolved = shutil.which(cmd[0])
    if resolved and resolved.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c"]
    return []


async def run_command(cmd, timeout):
    """Run a command asynchronously, capturing stdout and stderr.

    Returns (returncode, stdout, stderr). stdin is DEVNULL so the child
    never waits on terminal input. Raises asyncio.TimeoutError on timeout
    (the process is killed first).
    """
    proc = await asyncio.create_subprocess_exec(
        *(_windows_launch_prefix(cmd) + cmd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        stdin=asyncio.subprocess.DEVNULL,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise
    return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def parse_claude_output(stdout):
    """claude -p --output-format json prints one JSON object; the answer is in 'result'."""
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        return stdout.strip(), None
    return (data.get("result") or "").strip(), data.get("total_cost_usd")


async def ask_claude(prompt, timeout):
    if not cli_available("claude"):
        return {
            "cli": "claude",
            "ok": False,
            "error": "The 'claude' command was not found on PATH. Install Claude Code and sign in, then try again.",
        }
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--max-turns", "5"]
    started = time.monotonic()
    try:
        code, stdout, stderr = await run_command(cmd, timeout)
    except asyncio.TimeoutError:
        return {"cli": "claude", "ok": False, "error": f"Timed out after {timeout} seconds."}
    elapsed = time.monotonic() - started
    if code != 0:
        return {
            "cli": "claude",
            "ok": False,
            "error": f"Exited with code {code}. Stderr: {stderr.strip()[-1000:]}",
            "seconds": elapsed,
        }
    answer, cost = parse_claude_output(stdout)
    if not answer:
        return {
            "cli": "claude",
            "ok": False,
            "error": "No answer in the output. Raw output: " + stdout.strip()[:500],
            "seconds": elapsed,
        }
    return {"cli": "claude", "ok": True, "answer": answer, "cost_usd": cost, "seconds": elapsed}


async def ask_codex(prompt, timeout, model=None):
    if not cli_available("codex"):
        return {
            "cli": "codex",
            "ok": False,
            "error": "The 'codex' command was not found on PATH. Install the Codex CLI and sign in, then try again.",
        }
    out_file = os.path.join(tempfile.gettempdir(), f"codex_last_{os.getpid()}.txt")
    cmd = ["codex", "exec"]
    if model:
        cmd += ["-m", model]
    cmd += [
        "--skip-git-repo-check",
        "--sandbox", "read-only",
        "-o", out_file,
        prompt,
    ]
    started = time.monotonic()
    try:
        code, stdout, stderr = await run_command(cmd, timeout)
    except asyncio.TimeoutError:
        return {"cli": "codex", "ok": False, "error": f"Timed out after {timeout} seconds."}
    elapsed = time.monotonic() - started
    try:
        if code != 0:
            return {
                "cli": "codex",
                "ok": False,
                "error": f"Exited with code {code}. Stderr: {stderr.strip()[-1000:]}",
                "seconds": elapsed,
            }
        answer = ""
        if os.path.exists(out_file):
            with open(out_file, "r", encoding="utf-8") as f:
                answer = f.read().strip()
        if not answer:
            answer = stdout.strip()
        if not answer:
            return {"cli": "codex", "ok": False, "error": "No answer in the output.", "seconds": elapsed}
        return {"cli": "codex", "ok": True, "answer": answer, "seconds": elapsed}
    finally:
        try:
            os.remove(out_file)
        except OSError:
            pass


async def main_async(args):
    tasks = []
    if args.cli in ("claude", "both"):
        tasks.append(ask_claude(args.prompt, args.timeout))
    if args.cli in ("codex", "both"):
        tasks.append(ask_codex(args.prompt, args.timeout, args.codex_model))
    if not tasks:
        print("Nothing to run.")
        return 1

    print(f"Prompt: {args.prompt}")
    print(f"Asking: {args.cli} (timeout {args.timeout}s)")
    if args.codex_model:
        print(f"Codex model: {args.codex_model}")
    print()

    started = time.monotonic()
    results = await asyncio.gather(*tasks)
    total = time.monotonic() - started

    any_ok = False
    for result in results:
        print(f"===== {result['cli']} =====")
        if result["ok"]:
            any_ok = True
            print(result["answer"])
            print()
            extra = f"({result['seconds']:.1f}s"
            if result.get("cost_usd") is not None:
                extra += f", cost ${result['cost_usd']}"
            extra += ")"
            print(extra)
        else:
            print(f"FAILED: {result['error']}")
        print()
    print(f"Total wall time: {total:.1f}s (the CLIs ran at the same time)")
    return 0 if any_ok else 1


def main():
    parser = argparse.ArgumentParser(
        description="Ask a subscription-billed coding CLI from Python, asynchronously."
    )
    parser.add_argument(
        "--cli",
        choices=["claude", "codex", "both"],
        default="both",
        help="Which CLI to ask (default: both, at the same time).",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help="Prompt to send to the CLI.",
    )
    parser.add_argument(
        "--codex-model",
        default=None,
        help="Model for Codex, passed as -m (e.g. gpt-6.1-sol). Without it, Codex uses its configured default. Useful when the configured model was retired for ChatGPT sign-in.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help="Seconds before a CLI run is killed (default: 300).",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
