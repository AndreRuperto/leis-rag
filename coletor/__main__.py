"""Uso: python -m coletor [--verificar | --uma-vez | --novo-token]. Saída 0 é sucesso, 1 é falha."""
import argparse
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

from . import claude
from .site import Refused, Site, Unavailable

SITE = "https://leis-web.up.railway.app"
VAULT = ("leis-rag-coletor", "token")
MAX_ANSWER = 20000


def say(text):
    print(time.strftime("%H:%M:%S"), text, flush=True)


def read_token():
    """Do cofre do sistema; a variável de ambiente serve para teste."""
    token = os.getenv("LEGAL_COLLECTOR_TOKEN", "").strip()
    if token:
        return token
    try:
        import keyring
        return (keyring.get_password(*VAULT) or "").strip()
    except Exception:
        return ""


def new_token():
    """Cria o token, guarda no cofre e copia para colar no Railway. O valor nunca aparece na tela."""
    import keyring
    token = secrets.token_urlsafe(32)
    subprocess.run(["clip"], input=token, text=True, check=True)
    keyring.set_password(*VAULT, token)
    print("Token novo guardado no cofre do Windows e copiado. Cole no Railway, em LEGAL_COLLECTOR_TOKEN.")
    print("Depois de colar, copie outra coisa qualquer para tirar o token da área de transferência.")


def verify(site, program, account):
    """Lista de (item, passou, o que fazer). Não gasta limite da assinatura."""
    checks = [("Claude Code instalado", bool(program), "Instale o Claude Code neste PC.")]
    if program:
        missing = claude.missing_isolation(program, account)
        checks.append(("Opções de isolamento", not missing, "O Claude Code mudou e perdeu: " + ", ".join(missing)))
        logged, plan = claude.logged_in(program, account)
        checks.append((f"Login por assinatura ({plan or 'nenhuma'})", logged, "Entre de novo na conta desta pasta."))
    if not site:
        return checks + [("Token do coletor", False, "Rode python -m coletor --novo-token.")]
    try:
        checks.append(("Site com o coletor ativado", site.configured(), "Falta LEGAL_COLLECTOR_TOKEN no Railway."))
        checks.append(("Token aceito pelo site", site.check_token(), "O site não reconheceu a verificação."))
    except Refused:
        checks.append(("Token aceito pelo site", False, "O token daqui é diferente do que está no Railway."))
    except Unavailable as exc:
        checks.append(("Site no ar", False, str(exc)))
    return checks


def handle(site, program, account, model, secret):
    """Espera uma tarefa e responde. Devolve se havia tarefa."""
    task = site.next_task()
    if not task:
        return False
    start = time.monotonic()
    try:
        text = claude.answer(program, account, task["instructions"], task["input"], model)
        if secret in text or len(text) > MAX_ANSWER:
            raise claude.ClaudeError("falha", "resposta recusada")
        result, note = {"answer": text}, "respondida"
    except claude.ClaudeError as exc:
        result, note = {"error": exc.code}, f"falhou ({exc.code}: {exc})"
    for attempt in range(3):
        try:
            delivered = site.deliver(task["id"], **result)
            break
        except Unavailable:
            time.sleep(2 * (attempt + 1))
    else:
        delivered = False
    # Nunca mostra a pergunta nem a resposta.
    say(f"Pergunta {note} em {time.monotonic() - start:.0f} s" + ("" if delivered else "; o site não recebeu"))
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m coletor", description=__import__("coletor").__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--verificar", action="store_true", help="confere login, isolamento, token e site, sem gastar limite")
    action.add_argument("--uma-vez", action="store_true", help="espera uma pergunta (até 20 s), responde e sai")
    action.add_argument("--novo-token", action="store_true", help="cria o token, guarda no cofre e copia")
    parser.add_argument("--json", action="store_true", help="saída do --verificar em JSON")
    parser.add_argument("--site", default=SITE)
    parser.add_argument("--conta", type=Path, default=Path.home() / ".claude-dev", help="pasta de login do Claude Code")
    parser.add_argument("--modelo", default=claude.MODEL)
    args = parser.parse_args(argv)
    if args.novo_token:
        new_token()
        return 0

    token = read_token()
    site = Site(args.site, token) if token else None
    program = claude.find()
    checks = verify(site, program, args.conta)
    ok = all(passed for _, passed, _ in checks)
    if args.json and args.verificar:
        print(json.dumps({"ok": ok, "itens": [{"item": item, "ok": passed, "acao": None if passed else fix}
                                               for item, passed, fix in checks]}, ensure_ascii=False))
    elif args.verificar or not ok:
        for item, passed, fix in checks:
            print(("OK     " if passed else "FALTA  ") + item + ("" if passed else ". " + fix))
    if args.verificar or not ok:
        return 0 if ok else 1

    say(f"Coletor ligado em {site.url}, modelo {args.modelo}. Ctrl+C para desligar.")
    pause = 5
    while True:
        try:
            handle(site, program, args.conta, args.modelo, token)
            pause = 5
        except Refused:
            say("O site recusou o token. Rode com --verificar.")
            return 1
        except Unavailable as exc:
            say(f"Site indisponível ({exc}). Nova tentativa em {pause} s.")
            if args.uma_vez:
                return 1
            time.sleep(pause)
            pause = min(pause * 2, 60)
        if args.uma_vez:
            return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("Coletor desligado.")
