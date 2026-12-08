#!/usr/bin/env python3
"""
meta_api_experiment.py -- call a Muse model from Python with an API key.

No model runs on your computer. This script is only an API client: it sends
your prompt to Meta's hosted Model API and prints the reply. That is why it
works fine on any machine, including an 8 GB Mac. The heavy lifting happens
on Meta's servers.

SETUP
1.  Install the OpenAI Python package (Meta's Model API is OpenAI-compatible,
    so this one package drives it):

        pip install openai

2.  Get an API key and put it in an environment variable. Never paste a key
    into this file.

    Dashboard: https://dev.meta.ai
    Windows PowerShell (this session only):
        $env:MODEL_API_KEY = "paste-your-key-here"
    Windows PowerShell (persist it):
        setx MODEL_API_KEY "paste-your-key-here"
    then open a NEW terminal window so the change takes effect.

    macOS (zsh, this session only):
        export MODEL_API_KEY="paste-your-key-here"
    macOS (persist it, then open a new terminal):
        echo 'export MODEL_API_KEY="paste-your-key-here"' >> ~/.zshrc

THREE MODES
    chat      One prompt, one answer. The default. The conversation is
              saved to meta_chat_history.json, so the next run remembers
              this one (see HOW CONTEXT IS KEPT below).
                python meta_api_experiment.py
                python meta_api_experiment.py --prompt "What did I just ask you?"
                python meta_api_experiment.py --interactive
    agent     The model can call tools in your program, in a loop, until
              the job is done. This is the "AI doing things" pattern.
              Tools: get_current_time, save_note, list_notes, web_search,
              list_files, read_file.
                python meta_api_experiment.py --mode agent
                python meta_api_experiment.py --mode agent --prompt "What time is it, and save a note saying I ran my first AI agent."
                python meta_api_experiment.py --mode agent --prompt "What happened in the news yesterday? Search the web and summarize the top stories."
                python meta_api_experiment.py --mode agent --interactive
                python meta_api_experiment.py --mode agent --prompt "List the files in this folder and read the notes file."
    organize  Hand the model messy text and get back finished, organized
              output. Your program does no sorting or paraphrasing itself.
                python meta_api_experiment.py --mode organize
                python meta_api_experiment.py --mode organize --input messy_notes.txt

INTERACTIVE MODE
    --interactive loops with input("Prompt (blank to exit): ") until you
    enter a blank line, press Ctrl+D, or press Ctrl+C. History is saved
    after every turn, so each prompt in the session sees the ones before
    it, and the next run picks up where this one left off. A blank line
    exits the loop with break, so the program ends cleanly (exit code 0);
    sys.exit(1) would tell the shell the program failed, so it is the
    wrong way to quit on purpose.

LOCAL FILE TOOLS (agent mode)
    list_files lists a folder and read_file reads a text file, so the
    model can find and read files in the project instead of only knowing
    what you paste into the prompt. Both only work inside SAFE_BASE,
    the folder the script runs from; a path outside it is refused.
    That matters because a file the model reads can carry instructions
    just like a prompt can, and because credential files live outside
    the project. read_file returns at most 20,000 characters, so one
    big file cannot eat the whole context window; ask for a smaller
    piece, or a summary, if a file is cut off.

    Ron's @Timed is imported at the top (from local_fubctions, falling
    back to local_functions) and wrapped around the two sync model-call
    functions, run_chat and run_agent, so each call prints how long it
    took. If the import file is not next to the script, the script
    still runs and the timing lines are simply skipped.

WHY THE MODEL CANNOT KNOW YESTERDAY'S NEWS
    A model only knows two things: what was baked into it when it was
    trained, and what you put in the prompt. Muse Spark 1.3 was trained
    on data up to January 2026, so anything after that is outside its
    knowledge, and asking it in December 2026 does not update it. It has
    no browser and no live feed; the API call is just your prompt going
    up and text coming back. That is why it honestly said its knowledge
    stops in January 2026.

    The fix is not a newer model, it is a tool: your program fetches
    fresh facts and hands them to the model. That is what web_search
    does in agent mode. The model decides it needs current information,
    calls web_search, your code fetches the results from DuckDuckGo
    (no key needed), and the model answers from that text. Same idea as
    get_current_time: the model cannot know the time either, so your
    code tells it.

HOW CONTEXT IS KEPT BETWEEN PROMPTS
    Every API call is stateless: the model remembers nothing between
    calls. A conversation only exists because the program keeps the
    messages list and sends the whole list every time. That is the piece
    the tutorial you watched was building toward, and it is also why
    each run of this script used to start from zero.

    This version fixes that by saving the conversation to
    meta_chat_history.json (next to the script) after every chat and
    agent run, and loading it at the start of the next run. The saved
    list is just user and assistant turns; tool calls stay inside the
    run that made them. Only the last 20 messages (10 exchanges) are
    kept, so token use stays bounded. Use --fresh to start a new
    conversation, and --history <file> to use a different file.

WHAT ABOUT OTHER MODELS (GPT-6.1 SOL)?
    The script speaks the OpenAI-compatible API, so it works with any
    provider that does: point it at another base URL, key, and model.

        python meta_api_experiment.py --base-url https://api.openai.com/v1 --key-env OPENAI_API_KEY --model gpt-6.1-sol --reasoning-effort none

    Two things to know. First, a newer model only moves the cutoff
    later; it still has a cutoff, so it still cannot know yesterday's
    news without web_search. Switching models does not solve the news
    problem, search does. Second, an API key bills separately from a
    chat subscription: an OpenAI API key is pay-per-token, it does not
    draw on ChatGPT Plus, just as an Anthropic API key does not draw
    on Claude Pro. Check the model name in the provider's dashboard;
    if the provider rejects reasoning_effort, pass --reasoning-effort none.

Muse Spark is a reasoning model, so the script sets reasoning_effort to "low"
by default to keep the thinking-token cost down; use --reasoning-effort
medium or high when the question is hard.

The agent's tools are ordinary Python functions at the bottom of this file:
get_current_time, save_note, list_notes, web_search, list_files, read_file. The model only ever
returns text; your code runs the tools it asks for. Add your own tool by
writing a function, describing it in TOOLS, and adding it to TOOL_FUNCTIONS.

WHAT ABOUT LLAMA?
Meta retired its own hosted Llama API public preview on July 6, 2026. That
is why the old Llama console (llama.developer.meta.com) redirects to
dev.meta.ai and there is no Llama option on the dashboard. Llama models
still exist: they are open-weight, so third-party hosts run them now, such
as Groq, Together AI, OpenRouter, and AWS Bedrock. They all follow the same
pattern as this script: sign up, create a key, point an OpenAI-compatible
client at their base URL.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from html import unescape
from pathlib import Path

try:
    import openai
    from openai import AsyncOpenAI, OpenAI
except ImportError:
    print("The 'openai' package is not installed. Run: pip install openai")
    sys.exit(1)


# Ron's own timer, from his local_fubctions.py (also tries local_functions,
# in case the file was renamed). If it is not next to the script, the script
# still runs and the timing lines are simply skipped.
try:
    from local_fubctions import Timed
except ImportError:
    try:
        from local_functions import Timed
    except ImportError:
        Timed = None


def _timed(func):
    """Wrap a sync function with Ron's @Timed when it is available; otherwise
    return the function unchanged. Only sync functions are wrapped: timing
    an async function this way would only measure starting the coroutine,
    not running it."""
    return Timed(func) if Timed is not None else func


BASE_URL = "https://api.meta.ai/v1"
MODEL = "muse-spark-1.3"
KEY_ENV = "MODEL_API_KEY"
KEY_DASHBOARD = "https://dev.meta.ai"
DEFAULT_PROMPT = "In two sentences, what is a REST API?"
DEFAULT_AGENT_PROMPT = "What time is it, and save a note saying I ran my first AI agent."
NOTES_FILE = "notes.txt"
HISTORY_FILE = "meta_chat_history.json"
MAX_HISTORY_MESSAGES = 20  # 10 exchanges; keeps token use bounded.
MAX_AGENT_STEPS = 5

MESSY_SAMPLE = """bought MNQ at 21400 sold half at +100 ticks runner trailed 30
tuesday loss -100 stomped early maybe too early
monday +200 target hit walked away
news said fed meeting wednesday bias bearish morning note
wednesday no trade, range day, box never broke
thursday +100 then gave back 50, stopped at breakeven
"""


# ---------------------------------------------------------------------------
# Conversation history: the fix for "every prompt starts from zero".
# Each API call is stateless, so the program keeps the messages list in a
# file and resends the whole list every time. Only plain user/assistant
# turns are saved; tool calls stay inside the run that made them.
# ---------------------------------------------------------------------------

def load_history(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return []
    kept = []
    for m in data if isinstance(data, list) else []:
        if (
            isinstance(m, dict)
            and m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str)
        ):
            kept.append({"role": m["role"], "content": m["content"]})
    return kept[-MAX_HISTORY_MESSAGES:]


def save_history(path, messages):
    trimmed = [
        m for m in messages if m.get("role") in ("user", "assistant")
    ][-MAX_HISTORY_MESSAGES:]
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(trimmed, f, ensure_ascii=False, indent=2)
    except OSError as exc:
        print(f"Warning: could not save history to {path}: {exc}")


def completion_kwargs(model, messages, reasoning_effort, tools=None):
    kwargs = {"model": model, "messages": messages}
    if reasoning_effort and reasoning_effort != "none":
        kwargs["reasoning_effort"] = reasoning_effort
    if tools is not None:
        kwargs["tools"] = tools
    return kwargs


def build_messages(prompt, history=None):
    # Muse Spark prefers "developer" over "system" for instructions.
    messages = [{"role": "developer", "content": "Answer clearly and briefly."}]
    messages.extend(history or [])
    messages.append({"role": "user", "content": prompt})
    return messages


def print_usage(usage):
    if usage is None:
        return
    print()
    print("--- usage ---")
    print(f"prompt tokens:     {usage.prompt_tokens}")
    print(f"completion tokens: {usage.completion_tokens}")
    print(f"total tokens:      {usage.total_tokens}")
    details = getattr(usage, "completion_tokens_details", None)
    reasoning = getattr(details, "reasoning_tokens", None) if details else None
    if reasoning:
        print(f"reasoning tokens:  {reasoning} (billed as output)")


def print_result(response):
    print(response.choices[0].message.content)
    print_usage(response.usage)


def show_elapsed(label, timed_func):
    elapsed = getattr(timed_func, "elapsed", None)
    if elapsed:
        print(f"[TIMED] {label} took {elapsed:.2f} s")


@_timed
def run_chat(client, prompt, model, reasoning_effort, history=None):
    response = client.chat.completions.create(
        **completion_kwargs(
            model, build_messages(prompt, history), reasoning_effort
        )
    )
    print_result(response)
    return response.choices[0].message.content


async def run_chat_async(client, prompt, model, reasoning_effort, history=None):
    response = await client.chat.completions.create(
        **completion_kwargs(
            model, build_messages(prompt, history), reasoning_effort
        )
    )
    print_result(response)
    return response.choices[0].message.content


def run_organize(client, text, model, reasoning_effort):
    messages = [
        {
            "role": "developer",
            "content": "Organize, sort, and paraphrase the input into a clear finished summary. Fix the structure, group related items, and return only the finished output, no commentary about what you did.",
        },
        {"role": "user", "content": text},
    ]
    response = client.chat.completions.create(
        **completion_kwargs(model, messages, reasoning_effort)
    )
    print_result(response)


async def run_organize_async(client, text, model, reasoning_effort):
    messages = [
        {
            "role": "developer",
            "content": "Organize, sort, and paraphrase the input into a clear finished summary. Fix the structure, group related items, and return only the finished output, no commentary about what you did.",
        },
        {"role": "user", "content": text},
    ]
    response = await client.chat.completions.create(
        **completion_kwargs(model, messages, reasoning_effort)
    )
    print_result(response)


# ---------------------------------------------------------------------------
# Agent tools: ordinary Python functions. The model asks for them by name;
# your code runs them. Nothing here is magic, and the model cannot call
# anything that is not listed in TOOLS below.
# ---------------------------------------------------------------------------

def tool_get_current_time():
    return datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")


def tool_save_note(text):
    with open(NOTES_FILE, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M')} - {text}\n")
    return f"Saved to {NOTES_FILE}: {text}"


def tool_list_notes():
    if not os.path.exists(NOTES_FILE):
        return "No notes saved yet."
    with open(NOTES_FILE, "r", encoding="utf-8") as f:
        content = f.read().strip()
    return content if content else "No notes saved yet."


def tool_web_search(query, count=5):
    """Search the web via DuckDuckGo (no API key) and return titles, URLs,
    and short snippets as plain text. This is how the model learns anything
    newer than its training cutoff: it calls this, your code fetches the
    results, and the model answers from them.

    DuckDuckGo sometimes answers automated requests with a bot-check page
    (HTTP 202, no results) instead of real results, so this retries a few
    times before giving up. If it still fails, the returned text says so,
    and the model should tell the user the search did not run instead of
    guessing at current facts."""
    try:
        count = int(count)
    except (TypeError, ValueError):
        count = 5
    count = max(1, min(count, 10))
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(query)
    user_agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    ]
    page = ""
    last_error = ""
    for attempt in range(3):
        req = urllib.request.Request(
            url, headers={"User-Agent": user_agents[attempt % len(user_agents)]}
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                page = resp.read().decode("utf-8", "replace")
        except Exception as exc:
            last_error = str(exc)
            page = ""
        links = re.findall(
            r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S
        )
        snippets = re.findall(
            r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S
        )
        if links:
            break
        if attempt < 2:
            time.sleep(2)
    else:
        if last_error:
            return (
                f"Web search failed ({last_error}). Tell the user the search "
                "did not run instead of guessing at current facts."
            )
        return (
            "Web search returned no results (DuckDuckGo showed its bot-check "
            "page instead). Tell the user the search did not run and suggest "
            "trying again in a minute instead of guessing at current facts."
        )
    out = []
    for (href, title), snippet in list(zip(links, snippets))[:count]:
        # DuckDuckGo wraps the real URL in //duckduckgo.com/l/?uddg=<encoded>.
        m = re.search(r"uddg=([^&]+)", href)
        real = urllib.parse.unquote(m.group(1)) if m else href
        if real.startswith("//"):
            real = "https:" + real
        title = unescape(re.sub(r"<[^>]+>", "", title)).strip()
        snippet = unescape(re.sub(r"<[^>]+>", " ", snippet)).strip()
        snippet = re.sub(r"\s+", " ", snippet)
        out.append(f"{title}\n{real}\n{snippet}")
    return "\n\n".join(out)


# Local file tools only work inside SAFE_BASE: the folder the script runs
# from. Change it to allow another folder. This keeps the model from
# reading files outside the project, like credential files, and keeps a
# file the model reads from steering it at files you did not intend.
SAFE_BASE = Path.cwd().resolve()
MAX_READ_CHARS = 20000  # one file cannot eat the whole context window.


def _safe_path(path):
    resolved = (SAFE_BASE / path).resolve()
    if not resolved.is_relative_to(SAFE_BASE):
        raise ValueError(f"Path is outside {SAFE_BASE}: {path}")
    return resolved


def tool_list_files(folder=""):
    target = _safe_path(folder) if folder else SAFE_BASE
    if not target.is_dir():
        return f"Not a folder: {folder or '.'}"
    return "\n".join(path.name for path in target.iterdir())


def tool_read_file(path):
    target = _safe_path(path)
    try:
        text = target.read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"No such file: {path}"
    except OSError as exc:
        return f"Could not read {path}: {exc}"
    if len(text) > MAX_READ_CHARS:
        return (
            text[:MAX_READ_CHARS]
            + f"\n\n[cut off after {MAX_READ_CHARS} characters; "
            "ask for a smaller piece or a summary of the rest]"
        )
    return text


TOOL_FUNCTIONS = {
    "get_current_time": tool_get_current_time,
    "save_note": tool_save_note,
    "list_notes": tool_list_notes,
    "web_search": tool_web_search,
    "list_files": tool_list_files,
    "read_file": tool_read_file,
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Get the current date and time.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_note",
            "description": "Save a short note to notes.txt in the current folder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "The note text to save."},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_notes",
            "description": "List all notes saved in notes.txt.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for current information (news, scores, prices, anything newer than the model's knowledge cutoff). Returns titles, URLs, and short snippets. Use it whenever the question needs facts from after January 2026.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query.",
                    },
                    "count": {
                        "type": "integer",
                        "description": "How many results to return (default 5, max 10).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List the files and folders inside a folder in the project. Use it to find a file before reading it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "folder": {
                        "type": "string",
                        "description": "Folder to list, relative to the project folder. Empty means the project folder itself.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file in the project and return its contents (at most 20,000 characters). Only files inside the project folder can be read.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file, relative to the project folder.",
                    },
                },
                "required": ["path"],
            },
        },
    },
]


@_timed
def run_agent(client, prompt, model, reasoning_effort, history=None):
    messages = [
        {
            "role": "developer",
            "content": "You are a helpful assistant. Use the tools provided whenever they help complete the request. If the question needs current information, use web_search first and answer from the results. When a tool result answers the question, say so in your final reply.",
        },
    ]
    messages.extend(history or [])
    messages.append({"role": "user", "content": prompt})
    for step in range(1, MAX_AGENT_STEPS + 1):
        response = client.chat.completions.create(
            **completion_kwargs(model, messages, reasoning_effort, tools=TOOLS)
        )
        message = response.choices[0].message
        print(f"--- step {step} (finish: {response.choices[0].finish_reason}) ---")
        if not message.tool_calls:
            print(message.content)
            print_usage(response.usage)
            return message.content
        messages.append(message)
        for call in message.tool_calls:
            name = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            print(f"Tool call: {name}({args})")
            func = TOOL_FUNCTIONS.get(name)
            if func is None:
                result = f"Unknown tool: {name}"
            else:
                try:
                    result = func(**args)
                except Exception as exc:
                    result = f"Tool {name} failed: {exc}"
            print(f"Tool result: {result}")
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": str(result)}
            )
    print(f"Stopped after {MAX_AGENT_STEPS} steps without a final answer.")
    return None


def main():
    parser = argparse.ArgumentParser(
        description="Send prompts to a Muse model via Meta's Model API."
    )
    parser.add_argument(
        "--mode",
        choices=["chat", "agent", "organize"],
        default="chat",
        help="chat = one prompt, one answer (default); agent = the model calls "
        "tools in a loop until the job is done; organize = the model turns "
        "messy text into finished output.",
    )
    parser.add_argument(
        "--prompt",
        default=None,
        help="Prompt to send. Defaults depend on the mode.",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="Text file to organize (organize mode). Without it, a built-in sample is used.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Override the default model (muse-spark-1.3).",
    )
    parser.add_argument(
        "--base-url",
        default=BASE_URL,
        help="API base URL (default Meta's Model API). Use another provider's "
        "OpenAI-compatible URL with --key-env and --model, e.g. "
        "https://api.openai.com/v1.",
    )
    parser.add_argument(
        "--key-env",
        default=KEY_ENV,
        help="Environment variable holding the API key (default MODEL_API_KEY).",
    )
    parser.add_argument(
        "--reasoning-effort",
        choices=["minimal", "low", "medium", "high", "none"],
        default="low",
        help="How hard Muse Spark thinks before answering. Use none for "
        "providers or models that reject reasoning_effort.",
    )
    parser.add_argument(
        "--history",
        default=HISTORY_FILE,
        help="Conversation history file (default meta_chat_history.json). "
        "Chat and agent runs load it at the start and save back to it.",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Start a new conversation; ignore any saved history for this run.",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Loop with an input prompt (chat and agent modes). Blank line, "
        "Ctrl+D, or Ctrl+C exits cleanly. History saves after every turn.",
    )
    parser.add_argument(
        "--async",
        dest="use_async",
        action="store_true",
        help="Use the async client (chat and organize modes; agent mode is sync only).",
    )
    args = parser.parse_args()

    api_key = os.environ.get(args.key_env)
    if not api_key:
        print(f"No API key found. Set the {args.key_env} environment variable:")
        print()
        print(f"    PowerShell:  $env:{args.key_env} = \"paste-your-key-here\"")
        print(f"    (or persist it with: setx {args.key_env} \"paste-your-key-here\")")
        print(f"    zsh:         export {args.key_env}=\"paste-your-key-here\"")
        print()
        if args.base_url == BASE_URL:
            print(f"Get a key at: {KEY_DASHBOARD}")
        else:
            print("Get a key from that provider's dashboard.")
        sys.exit(1)

    model = args.model or MODEL
    prompt = args.prompt
    if prompt is None:
        prompt = DEFAULT_AGENT_PROMPT if args.mode == "agent" else DEFAULT_PROMPT

    print(f"Mode:     {args.mode}")
    print(f"Model:    {model}")
    print(f"API:      {args.base_url}")

    history = []
    if args.mode in ("chat", "agent"):
        if args.fresh:
            print(f"History:  fresh conversation (--fresh); saved history ignored")
        else:
            history = load_history(args.history)
            if history:
                print(
                    f"History:  {len(history)} message(s) loaded from {args.history}"
                )
            else:
                print(f"History:  none yet (will save to {args.history})")

    if args.interactive and args.mode == "organize":
        print("Note: --interactive applies to chat and agent modes; organize runs once.")
        print()
        args.interactive = False

    text = None
    if args.mode == "organize":
        if args.input:
            try:
                with open(args.input, "r", encoding="utf-8") as f:
                    text = f.read()
            except FileNotFoundError:
                print(f"Could not find input file: {args.input}")
                sys.exit(1)
            print(f"Input:    {args.input} ({len(text)} characters)")
        else:
            text = MESSY_SAMPLE
            print("Input:    built-in messy sample (pass --input <file> for your own text)")
    elif not args.interactive:
        print(f"Prompt:   {prompt}")
    print()

    reply = None
    try:
        if args.interactive:
            # Interactive loop: keep asking until a blank line, Ctrl+D, or
            # Ctrl+C. History is saved after every turn, so context survives
            # both the next prompt in this session and the next run. A blank
            # line ends the loop with break, so the program exits cleanly
            # (exit code 0); sys.exit(1) would tell the shell it failed.
            if args.use_async:
                print("Note: interactive mode runs sync; --async is ignored.")
                print()
            client = OpenAI(base_url=args.base_url, api_key=api_key)
            while True:
                try:
                    prompt = input("Prompt (blank to exit): ")
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if not prompt.strip():
                    break
                print()
                if args.mode == "agent":
                    reply = run_agent(
                        client, prompt, model, args.reasoning_effort, history
                    )
                    show_elapsed("agent", run_agent)
                else:
                    reply = run_chat(
                        client, prompt, model, args.reasoning_effort, history
                    )
                    show_elapsed("chat", run_chat)
                if reply:
                    history = history + [
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": reply},
                    ]
                    save_history(args.history, history)
                print()
        elif args.mode == "agent":
            if args.use_async:
                print("Note: agent mode runs sync; --async is ignored.")
                print()
            client = OpenAI(base_url=args.base_url, api_key=api_key)
            reply = run_agent(
                client, prompt, model, args.reasoning_effort, history
            )
            show_elapsed("agent", run_agent)
        elif args.mode == "organize":
            if args.use_async:
                import asyncio

                client = AsyncOpenAI(base_url=args.base_url, api_key=api_key)
                asyncio.run(
                    run_organize_async(client, text, model, args.reasoning_effort)
                )
            else:
                client = OpenAI(base_url=args.base_url, api_key=api_key)
                run_organize(client, text, model, args.reasoning_effort)
        else:
            if args.use_async:
                import asyncio

                client = AsyncOpenAI(base_url=args.base_url, api_key=api_key)
                reply = asyncio.run(
                    run_chat_async(
                        client, prompt, model, args.reasoning_effort, history
                    )
                )
            else:
                client = OpenAI(base_url=args.base_url, api_key=api_key)
                reply = run_chat(
                    client, prompt, model, args.reasoning_effort, history
                )
                show_elapsed("chat", run_chat)
    except openai.AuthenticationError:
        print("The API key was rejected. Check the key and that it belongs to")
        print("that provider's API dashboard.")
        sys.exit(1)
    except openai.RateLimitError:
        print("Rate limited. Wait a bit and try again.")
        sys.exit(1)
    except openai.APIConnectionError:
        print("Could not reach the API. Check your internet connection and try again.")
        sys.exit(1)
    except openai.APIError as exc:
        print(f"The API returned an error: {exc}")
        sys.exit(1)

    # Save the new exchange so the next run has this run's context.
    # (Interactive mode already saves after every turn, so skip it here.)
    if reply and args.mode in ("chat", "agent") and not args.interactive:
        history = history + [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": reply},
        ]
        save_history(args.history, history)


if __name__ == "__main__":
    main()
