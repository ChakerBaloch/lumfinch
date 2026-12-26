"""Which AI does the work, how a person signs in to it, and how one step is run on it.

- ChatGPT: OpenAI's Codex CLI with the person's own ChatGPT plan.
- Claude: Anthropic's Claude Code, unmodified, with the person's own Claude account. The sign-in is Claude Code's own.
- All others: Codex CLI through OpenRouter, one pay-as-you-go account for many AIs.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple, Optional

AUTH = Path(os.environ.get("CODEX_HOME", "/auth"))
OPENROUTER = "https://openrouter.ai"
SPEND_LIMIT = 10    # dollars, suggested on OpenRouter's page; the person can change it there


class Choice(NamedTuple):
    key: str                        # what is typed and saved
    name: str
    company: str                    # who receives the person's words and sheet
    pays: str
    via: str                        # chatgpt, claude or openrouter
    model: Optional[str] = None     # None: the default of the person's plan


PLAN_NOTE, CREDIT_NOTE = "uses your {} plan", "pay as you go, through OpenRouter"
CHOICES = [
    Choice("chatgpt", "ChatGPT", "OpenAI", PLAN_NOTE.format("ChatGPT"), "chatgpt"),
    Choice("claude", "Claude", "Anthropic", PLAN_NOTE.format("Claude"), "claude"),
    Choice("gemini", "Gemini", "OpenRouter and Google", CREDIT_NOTE, "openrouter", "~google/gemini-flash-latest"),
    Choice("grok", "Grok", "OpenRouter and xAI", CREDIT_NOTE, "openrouter", "~x-ai/grok-latest"),
    Choice("deepseek", "DeepSeek", "OpenRouter and the company running DeepSeek", CREDIT_NOTE + ", low cost", "openrouter",
           "~deepseek/deepseek-pro-latest"),
]
OTHER_NAMES = {"gpt": "chatgpt", "openai": "chatgpt", "chat gpt": "chatgpt", "anthropic": "claude", "google": "gemini"}
SWITCH = re.compile(r"(?:please |can you |could you )?(?:switch|change)(?: over)?(?: to| the| my)? (.+?)(?: please)?[.!?]*", re.I)
MENU_WORDS = {"model", "models", "ai", "the model", "the ai", "another model", "another ai", "a different ai", "a different model"}


def find(text):
    """The choice for a number, a name, or an exact model name; None if there is none."""
    word = " ".join(str(text).split())
    low = OTHER_NAMES.get(word.lower(), word.lower())
    if low.isdigit():
        return CHOICES[int(low) - 1] if 0 < int(low) <= len(CHOICES) else None
    for c in CHOICES:
        if low == c.key:
            return c
    if re.fullmatch(r"~?[\w.-]+/[\w.:-]+", word):
        return Choice(word, word, "OpenRouter and the company running that AI", CREDIT_NOTE, "openrouter", word)
    if re.fullmatch(r"gpt-[\w.-]+", low):
        return CHOICES[0]._replace(key=low, name=f"ChatGPT ({low})", model=low)
    if re.fullmatch(r"claude-[\w.-]+|opus|sonnet|haiku|fable", low):
        return CHOICES[1]._replace(key=low, name=f"Claude ({low})", model=low)
    return None


def switch_request(text):
    """'/model claude' or 'switch to claude' gives 'claude'; '/model' gives ''. None: not about switching."""
    if text.split(" ")[0] in ("/model", "/models", "/ai"):
        return text.partition(" ")[2].strip()
    said = SWITCH.fullmatch(text.strip())
    if said and said[1].lower() in MENU_WORDS:
        return ""
    return said[1] if said and find(said[1]) and not said[1].isdigit() else None


USED_UP = re.compile(r"(usage|session|weekly|daily|hour) limit|hit your .*limit|insufficient credits|(more|enough|out of) credits|\b402\b", re.I)


# --- The saved choice -----------------------------------------------------

def saved(workspace):
    try:
        return find(json.loads((workspace / ".agent" / "model.json").read_text())["use"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save(workspace, choice):
    (workspace / ".agent").mkdir(exist_ok=True)
    (workspace / ".agent" / "model.json").write_text(json.dumps({"use": choice.key}))


# --- Signing in -----------------------------------------------------------

def key_file():
    return AUTH / "openrouter.key"


def claude_env():
    return {**os.environ, "CLAUDE_CONFIG_DIR": str(AUTH / "claude"), "DISABLE_AUTOUPDATER": "1"}


def signed_in(choice):
    if choice.via == "openrouter":
        return key_file().exists()
    if choice.via == "claude":
        r = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True, env=claude_env())
        try:
            return bool(json.loads(r.stdout)["loggedIn"])
        except (ValueError, KeyError, TypeError):
            return False
    r = subprocess.run(["codex", "login", "status"], capture_output=True, text=True)
    # An API key would be billed separately from the plan, so it does not count.
    return r.returncode == 0 and "chatgpt" in (r.stdout + r.stderr).lower()


def sign_in(choice, ask):
    """Let the person sign in on the company's own page. True if it worked."""
    print(f"\n{choice.name} needs you to sign in once. It {choice.pays}." if choice.via != "openrouter" else
          f"\n{choice.name} works through OpenRouter, a service that connects you to many AIs with one account.\n"
          f"You add a little money there first. We suggest a limit of ${SPEND_LIMIT}; you can change it on their page.")
    answer = ask("Sign in now? (yes/no) ")
    if not answer or answer.lower() not in ("y", "yes"):
        return False
    if choice.via == "openrouter":
        return sign_in_openrouter(ask)
    if choice.via == "claude":
        subprocess.run(["claude", "auth", "login"], env=claude_env())
    else:
        subprocess.run(["codex", "login", "--device-auth"])
    return signed_in(choice)


def sign_in_openrouter(ask):
    proof = secrets.token_urlsafe(32)       # makes the pasted code useless to anyone else
    challenge = base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest()).rstrip(b"=").decode()
    print(f"\n1. Open this page and sign in:\n\n   {OPENROUTER}/auth?code_challenge={challenge}&code_challenge_method=S256"
          f"&key_label=sheet-helper&limit={SPEND_LIMIT}\n\n2. Copy the code it shows you.")
    code = ask("3. Paste the code here: ")
    if not code:
        return False
    body = json.dumps({"code": code, "code_verifier": proof, "code_challenge_method": "S256"}).encode()
    request = urllib.request.Request(f"{OPENROUTER}/api/v1/auth/keys", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            key = json.load(r)["key"]
    except (urllib.error.URLError, OSError, ValueError, KeyError):
        print("That code did not work. Codes last ten minutes and work once, so please try again.")
        return False
    with open(os.open(key_file(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(key)
    return True


def sign_out():
    subprocess.run(["codex", "logout"])
    subprocess.run(["claude", "auth", "logout"], env=claude_env())
    if key_file().exists():
        key_file().unlink()
        print(f"Removed the OpenRouter key from here. To cancel it completely, delete it at {OPENROUTER}/keys")


# --- Choosing -------------------------------------------------------------

def choose(ask, current=None, text=""):
    """Show the menu unless `text` already names an AI. Returns a signed-in choice, or None to leave things as they are."""
    if not text:
        with ThreadPoolExecutor() as pool:
            ready = list(pool.map(signed_in, CHOICES))
        print("\nWhich AI should help you?\n")
        for n, (c, ok) in enumerate(zip(CHOICES, ready), 1):
            state = "using now" if current and c.key == current.key else "ready" if ok else "sign in once"
            print(f"  {n}. {c.name:<9} {c.pays} ({state})")
        text = ask("\nType a number, or press Enter to change nothing: ")
        if not text:
            return None
    choice = find(text)
    if not choice:
        print("I don't know that one. Type /model to see the list.")
        return None
    if not signed_in(choice) and not sign_in(choice, ask):
        print(f"{choice.name} is not signed in, so nothing has changed.")
        return None
    return choice


# --- Running a step -------------------------------------------------------

# Parts of Codex that a sheet helper never uses. Each one is described to the model in every call.
UNUSED = [x for f in ("plugins", "apps", "multi_agent", "image_generation", "browser_use", "computer_use", "goals", "tool_suggest")
          for x in ("--disable", f)] + ["-c", "skills.include_instructions=false"]
# A quick, low-cost model of the same company turns words into steps.
PLANNER = {"chatgpt": "gpt-6.1-terra", "claude": "haiku"}


def plan_command(choice, schema, out, instructions, strong=False, image=None):
    """One small call without any tools. The instructions never change, so the company can cache them."""
    model = choice.model if strong else os.environ.get("PLANNER_MODEL") or PLANNER.get(choice.via, choice.model)
    effort = "medium" if strong else "low"
    if choice.via == "claude":
        return ["claude", "-p", "--output-format", "stream-json", "--verbose", "--json-schema", schema.read_text(), "--effort", effort,
                *(["--model", model] if model else []), "--system-prompt-file", str(instructions),
                # Claude opens a picture itself; it may read that one file and nothing else.
                *(["--tools", "Read", "--allowedTools", f"Read(/{Path(image).resolve()})"] if image else ["--tools", ""]), "--setting-sources", "",
                "--strict-mcp-config", "--no-session-persistence"], claude_env()
    cmd, env = command(choice._replace(model=model), schema, out, None, effort)
    return cmd[:-1] + (["-i", str(image)] if image else []) + ["--ephemeral", "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "view_image",
                       "-c", f'model_instructions_file="{instructions}"', "-"], env


def command(choice, schema, out, thread, effort):
    """The command line for one step, and its environment. The prompt goes to its input."""
    # The container is the sandbox, so neither app's own approvals are needed.
    if choice.via == "claude":
        cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--json-schema", schema.read_text(),
               "--effort", effort, "--dangerously-skip-permissions", "--setting-sources", "", "--strict-mcp-config"]
        cmd += ["--model", choice.model] if choice.model else []
        return cmd + (["--resume", thread] if thread else []), claude_env()
    cmd = ["codex", "exec"] + (["resume"] if thread else [])
    cmd += ["--json", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox",
            "--output-schema", str(schema), "-o", out, "--effort", effort, *UNUSED]
    if choice.model:
        cmd += ["--model", choice.model]
    if choice.via == "openrouter":
        p = "model_providers.openrouter"
        for setting in ('model_provider="openrouter"', f'{p}.name="openrouter"', f'{p}.base_url="{OPENROUTER}/api/v1"',
                        f'{p}.auth.command="cat"', f"{p}.auth.args={json.dumps([str(key_file())])}"):
            cmd += ["-c", setting]
    return cmd + ([thread] if thread else []) + ["-"], None


def read_event(event):
    """What one line of output says, the same for both apps: thread, error, commands run and final report."""
    kind, found = event.get("type"), {"commands": []}
    if kind == "thread.started":
        found["thread"] = event.get("thread_id")
    elif kind in ("turn.failed", "error"):
        detail = event.get("error") or event
        found["error"] = str(detail.get("message", detail)) if isinstance(detail, dict) else str(detail)
    elif kind == "item.completed" and (event.get("item") or {}).get("type") == "command_execution":
        found["commands"].append(str(event["item"].get("command", "")))
    elif kind == "turn.completed":
        u = event.get("usage") or {}
        found["usage"] = {"input": u.get("input_tokens", 0), "cached": u.get("cached_input_tokens", 0), "output": u.get("output_tokens", 0),
                          **({"reasoning": u["reasoning_output_tokens"]} if "reasoning_output_tokens" in u else {})}
    elif kind == "system" and event.get("subtype") == "init":
        found["thread"] = event.get("session_id")
    elif kind == "assistant":
        for part in (event.get("message") or {}).get("content") or []:
            if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") != "StructuredOutput":
                given = part.get("input") or {}
                found["commands"].append(str(given.get("command") or f"{part['name']} {given.get('file_path', '')}"))
    elif kind == "result":
        u = event.get("usage") or {}
        cached = u.get("cache_read_input_tokens", 0)
        found["usage"] = {"input": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + cached, "cached": cached,
                          "output": u.get("output_tokens", 0)}
        found["turns"] = event.get("num_turns")
        if event.get("structured_output") is not None:
            found["report"] = json.dumps(event["structured_output"])
        if event.get("is_error") or "report" not in found:
            found["error"] = str(event.get("result") or event.get("subtype") or "no answer")
    return found
