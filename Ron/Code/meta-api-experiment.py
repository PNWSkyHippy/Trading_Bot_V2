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
    chat      One prompt, one answer. The default.
                python meta_api_experiment.py
    agent     The model can call tools in your program, in a loop, until
              the job is done. This is the "AI doing things" pattern.
                python meta_api_experiment.py --mode agent
                python meta_api_experiment.py --mode agent --prompt "What time is it, and save a note saying I ran my first AI agent."
    organize  Hand the model messy text and get back finished, organized
              output. Your program does no sorting or paraphrasing itself.
                python meta_api_experiment.py --mode organize
                python meta_api_experiment.py --mode organize --input messy_notes.txt

Muse Spark is a reasoning model, so the script sets reasoning_effort to "low"
by default to keep the thinking-token cost down; use --reasoning-effort
medium or high when the question is hard.

The agent's tools are ordinary Python functions at the bottom of this file:
get_current_time, save_note, list_notes. The model only ever returns text;
your code runs the tools it asks for. Add your own tool by writing a
function, describing it in TOOLS, and adding it to TOOL_FUNCTIONS.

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
import sys
from datetime import datetime

try:
    import openai
    from openai import AsyncOpenAI, OpenAI
except ImportError:
    print("The 'openai' package is not installed. Run: pip install openai")
    sys.exit(1)


BASE_URL = "https://api.meta.ai/v1"
MODEL = "muse-spark-1.3"
KEY_ENV = "MODEL_API_KEY"
KEY_DASHBOARD = "https://dev.meta.ai"
DEFAULT_PROMPT = "In two sentences, what is a REST API?"
DEFAULT_AGENT_PROMPT = "What time is it, and save a note saying I ran my first AI agent."
NOTES_FILE = "notes.txt"
MAX_AGENT_STEPS = 5

MESSY_SAMPLE = """bought MNQ at 21400 sold half at +100 ticks runner trailed 30
tuesday loss -100 stomped early maybe too early
monday +200 target hit walked away
news said fed meeting wednesday bias bearish morning note
wednesday no trade, range day, box never broke
thursday +100 then gave back 50, stopped at breakeven
"""


def build_messages(prompt):
    # Muse Spark prefers "developer" over "system" for instructions.
    return [
        {"role": "developer", "content": "Answer clearly and briefly."},
        {"role": "user", "content": prompt},
    ]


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


def run_chat(client, prompt, model, reasoning_effort):
    response = client.chat.completions.create(
        model=model,
        messages=build_messages(prompt),
        reasoning_effort=reasoning_effort,
    )
    print_result(response)


async def run_chat_async(client, prompt, model, reasoning_effort):
    response = await client.chat.completions.create(
        model=model,
        messages=build_messages(prompt),
        reasoning_effort=reasoning_effort,
    )
    print_result(response)


def run_organize(client, text, model, reasoning_effort):
    messages = [
        {
            "role": "developer",
            "content": "Organize, sort, and paraphrase the input into a clear finished summary. Fix the structure, group related items, and return only the finished output, no commentary about what you did.",
        },
        {"role": "user", "content": text},
    ]
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        reasoning_effort=reasoning_effort,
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
        model=model,
        messages=messages,
        reasoning_effort=reasoning_effort,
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


TOOL_FUNCTIONS = {
    "get_current_time": tool_get_current_time,
    "save_note": tool_save_note,
    "list_notes": tool_list_notes,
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
]


def run_agent(client, prompt, model, reasoning_effort):
    messages = [
        {
            "role": "developer",
            "content": "You are a helpful assistant. Use the tools provided whenever they help complete the request. When a tool result answers the question, say so in your final reply.",
        },
        {"role": "user", "content": prompt},
    ]
    for step in range(1, MAX_AGENT_STEPS + 1):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOLS,
            reasoning_effort=reasoning_effort,
        )
        message = response.choices[0].message
        print(f"--- step {step} (finish: {response.choices[0].finish_reason}) ---")
        if not message.tool_calls:
            print(message.content)
            print_usage(response.usage)
            return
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
        "--reasoning-effort",
        choices=["minimal", "low", "medium", "high"],
        default="low",
        help="How hard Muse Spark thinks before answering.",
    )
    parser.add_argument(
        "--async",
        dest="use_async",
        action="store_true",
        help="Use the async client (chat and organize modes; agent mode is sync only).",
    )
    args = parser.parse_args()

    api_key = os.environ.get(KEY_ENV)
    if not api_key:
        print(f"No API key found. Set the {KEY_ENV} environment variable:")
        print()
        print(f"    PowerShell:  $env:{KEY_ENV} = \"paste-your-key-here\"")
        print(f"    (or persist it with: setx {KEY_ENV} \"paste-your-key-here\")")
        print(f"    zsh:         export {KEY_ENV}=\"paste-your-key-here\"")
        print()
        print(f"Get a key at: {KEY_DASHBOARD}")
        sys.exit(1)

    model = args.model or MODEL
    prompt = args.prompt
    if prompt is None:
        prompt = DEFAULT_AGENT_PROMPT if args.mode == "agent" else DEFAULT_PROMPT

    print(f"Mode:     {args.mode}")
    print(f"Model:    {model}")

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
    else:
        print(f"Prompt:   {prompt}")
    print()

    try:
        if args.mode == "agent":
            if args.use_async:
                print("Note: agent mode runs sync; --async is ignored.")
                print()
            client = OpenAI(base_url=BASE_URL, api_key=api_key)
            run_agent(client, prompt, model, args.reasoning_effort)
        elif args.mode == "organize":
            if args.use_async:
                import asyncio

                client = AsyncOpenAI(base_url=BASE_URL, api_key=api_key)
                asyncio.run(
                    run_organize_async(client, text, model, args.reasoning_effort)
                )
            else:
                client = OpenAI(base_url=BASE_URL, api_key=api_key)
                run_organize(client, text, model, args.reasoning_effort)
        else:
            if args.use_async:
                import asyncio

                client = AsyncOpenAI(base_url=BASE_URL, api_key=api_key)
                asyncio.run(
                    run_chat_async(client, prompt, model, args.reasoning_effort)
                )
            else:
                client = OpenAI(base_url=BASE_URL, api_key=api_key)
                run_chat(client, prompt, model, args.reasoning_effort)
    except openai.AuthenticationError:
        print("The API key was rejected. Check the key and that it belongs to")
        print(f"the Meta Model API dashboard: {KEY_DASHBOARD}")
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


if __name__ == "__main__":
    main()
