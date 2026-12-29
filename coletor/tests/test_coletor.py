"""O coletor com o Claude Code e o site simulados: nada é cobrado e nada sai do computador."""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from coletor import __main__ as cli
from coletor import claude
from coletor.site import Refused, Site, Unavailable

TOKEN = "token-ficticio-do-teste"
TASK = {"id": "t1", "provider": "claude", "instructions": "Responda.", "input": "pergunta pessoal; $(calc) & del *"}


@pytest.fixture
def program(monkeypatch):
    calls = []
    reply = {"stdout": json.dumps({"result": "Sim [1].", "is_error": False}), "returncode": 0, "stderr": ""}

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if isinstance(reply["stdout"], Exception):
            raise reply["stdout"]
        return SimpleNamespace(**reply)

    monkeypatch.setattr(claude.subprocess, "run", run)
    return SimpleNamespace(calls=calls, reply=reply)


def test_claude_runs_without_tools_and_the_question_stays_out_of_the_command(program, monkeypatch, tmp_path):
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "LEGAL_COLLECTOR_TOKEN", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "segredo")
    assert claude.answer("claude.exe", tmp_path, "Responda.", TASK["input"]) == "Sim [1]."
    args, kwargs = program.calls[0]
    assert args[args.index("--tools") + 1] == "" and set(claude.ISOLATION) <= set(args)
    assert kwargs["input"] == TASK["input"] and TASK["input"] not in args and not kwargs.get("shell")
    assert "leis-coletor-" in str(kwargs["cwd"])
    assert kwargs["env"]["CLAUDE_CONFIG_DIR"] == str(tmp_path) and "segredo" not in kwargs["env"].values()


@pytest.mark.parametrize("stdout, code", [
    (json.dumps({"is_error": True, "result": "Claude usage limit reached"}), "limite"),
    (json.dumps({"is_error": True, "result": "Not logged in · Please run /login"}), "login"),
    ("lixo", "falha"), (json.dumps({"result": ""}), "falha"),
    (subprocess.TimeoutExpired("claude", 1), "tempo"), (FileNotFoundError(), "falha"),
])
def test_failures_become_a_short_code(program, tmp_path, stdout, code):
    program.reply["stdout"] = stdout
    with pytest.raises(claude.ClaudeError) as failure:
        claude.answer("claude.exe", tmp_path, "i", "p")
    assert failure.value.code == code


def test_missing_isolation_option_is_noticed(program, tmp_path):
    program.reply["stdout"] = "  --safe-mode   x\n  --no-session-persistence  y\n"
    assert claude.missing_isolation("claude.exe", tmp_path) == ["--tools"]


class FakeSite:
    url = "https://exemplo.test"

    def __init__(self, failures=0):
        self.delivered, self.failures = [], failures

    def next_task(self):
        return dict(TASK)

    def deliver(self, task_id, **result):
        if self.failures:
            self.failures -= 1
            raise Unavailable("queda")
        self.delivered.append((task_id, result))
        return True


def test_answer_is_delivered_and_never_printed(monkeypatch, capsys):
    monkeypatch.setattr(cli.time, "sleep", lambda _s: None)
    monkeypatch.setattr(claude, "answer", lambda *a: "resposta reservada")
    site = FakeSite(failures=2)
    assert cli.handle(site, "claude", "conta", "sonnet", TOKEN)
    assert site.delivered == [("t1", {"answer": "resposta reservada"})]
    output = capsys.readouterr().out
    assert "respondida" in output and "reservada" not in output and "pessoal" not in output


@pytest.mark.parametrize("text", [f"o token é {TOKEN}", "x" * 20001])
def test_leaked_token_or_huge_answer_is_refused(monkeypatch, text):
    monkeypatch.setattr(claude, "answer", lambda *a: text)
    site = FakeSite()
    cli.handle(site, "claude", "conta", "sonnet", TOKEN)
    assert site.delivered == [("t1", {"error": "falha"})]


def test_does_not_start_when_a_check_fails(monkeypatch, capsys):
    monkeypatch.setenv("LEGAL_COLLECTOR_TOKEN", TOKEN)
    monkeypatch.setattr(claude, "find", lambda: "claude.exe")
    monkeypatch.setattr(cli, "verify", lambda *a: [("Opções de isolamento", False, "mudou")])
    monkeypatch.setattr(cli, "handle", lambda *a: pytest.fail("pegou tarefa"))
    assert cli.main([]) == 1 and "FALTA" in capsys.readouterr().out
    assert cli.main(["--verificar", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


@pytest.fixture
def server():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            seen.append((self.path, self.headers.get("Authorization")))
            status = {"/api/collector/next": 403, "/api/collector/tasks/verificacao": 409}.get(self.path, 302)
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/roubo")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield Site(f"http://127.0.0.1:{http.server_port}", TOKEN), seen
    http.shutdown()
    http.server_close()


def test_site_statuses_and_no_redirect(server):
    site, seen = server
    with pytest.raises(Refused):
        site.next_task()
    assert site.check_token()
    with pytest.raises(Unavailable):
        site.deliver("outra", answer="x")
    assert [path for path, _ in seen][-1] == "/api/collector/tasks/outra"
    assert {token for _, token in seen} == {f"Bearer {TOKEN}"}


def test_token_only_travels_over_https():
    with pytest.raises(ValueError):
        Site("http://exemplo.test", TOKEN)
