import os
import sys

from openai import OpenAI

BASE_URL = "https://api.meta.ai/v1"
MODEL = "muse-spark-1.3"
KEY_ENV = "OPENAI_API_KEY"
KEY_DASHBOARD = "https://dev.meta.ai"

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

client = OpenAI(base_url=BASE_URL, api_key=api_key)
MODEL = "muse-spark-1.3"

def trace(sender, receiver, text):
    print(f'   [{sender} => {receiver}] {text}')



while True:
    user_input = input("you -> harness: ")
    messages = [{"role": "user", "content": user_input}]

    trace("harness", "model", f"sendind a mssage")
    response = client.chat.completions.create(
        model=MODEL,
        messages= messages,
    )
    reply = response.choices[0].message
    trace("model", "harness", f"text reply ({len(reply.content)}) characters")
    print(f'harness -> you: {reply.content}')
    