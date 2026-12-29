"""Chama o Claude Code sem ferramentas: a pergunta é dado não confiável e só pode virar texto."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

TIMEOUT_SECONDS = 240
MODEL = "sonnet"
# Sem estas opções, a pergunta poderia ler arquivos do PC. O coletor não liga se alguma sumir do programa.
ISOLATION = ("--safe-mode", "--tools", "--no-session-persistence")
_LIMIT = re.compile(r"usage limit|rate limit|limit reached|hit your .*limit|quota|\b429\b", re.I)
_LOGIN = re.compile(r"log ?in|logged|authenticat|oauth|\b401\b", re.I)


class ClaudeError(Exception):
    """`code` é o único dado que sai do PC: login, limite, tempo ou falha."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code


def find():
    """O executável de verdade. O atalho .cmd do npm passa pelo cmd.exe, que estraga argumentos."""
    shim = shutil.which("claude")
    candidates = [Path.home() / ".local/bin/claude.exe"]
    if shim:
        candidates += [Path(shim).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe", Path(shim)]
    for path in candidates:
        if path.is_file() and (os.name != "nt" or path.suffix.lower() == ".exe"):
            return str(path)
    return None


def environment(account_dir):
    """Só a conta escolhida: uma chave de API no ambiente faria a resposta ser cobrada à parte."""
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("ANTHROPIC_", "CLAUDE", "LEGAL_", "OPENAI_"))}
    env["CLAUDE_CONFIG_DIR"] = str(account_dir)
    return env


def _run(args, account_dir, *, timeout, text="", cwd=None):
    return subprocess.run(args, input=text, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, cwd=cwd, env=environment(account_dir),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def missing_isolation(claude, account_dir):
    text = _run([claude, "--help"], account_dir, timeout=30).stdout
    return [option for option in ISOLATION if not re.search(rf"^\s+{option}\b", text, re.M)]


def logged_in(claude, account_dir):
    """(está logado com assinatura, plano)."""
    try:
        data = json.loads(_run([claude, "auth", "status", "--json"], account_dir, timeout=30).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False, None
    return bool(data.get("loggedIn")) and data.get("authMethod") == "claude.ai", data.get("subscriptionType")


def answer(claude, account_dir, instructions, prompt, model=MODEL):
    args = [claude, "-p", "--safe-mode", "--tools", "", "--no-session-persistence",
            "--output-format", "json", "--model", model, "--system-prompt", instructions]
    with tempfile.TemporaryDirectory(prefix="leis-coletor-") as empty:
        try:
            done = _run(args, account_dir, timeout=TIMEOUT_SECONDS, text=prompt, cwd=empty)
        except subprocess.TimeoutExpired as exc:
            raise ClaudeError("tempo") from exc
        except OSError as exc:
            raise ClaudeError("falha", type(exc).__name__) from exc
    try:
        data = json.loads(done.stdout)
    except ValueError:
        data = {}
    text = str(data.get("result") or "").strip()
    if done.returncode == 0 and text and not data.get("is_error"):
        return text
    reason = f"{text}\n{done.stderr}"
    code = "limite" if _LIMIT.search(reason) else "login" if _LOGIN.search(reason) else "falha"
    raise ClaudeError(code, f"código de saída {done.returncode}")
