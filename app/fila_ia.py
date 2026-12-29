"""Fila de perguntas que o coletor do dono responde no PC dele, com Claude Code ou Codex.

Fica na memória, de propósito: a pergunta não é gravada em banco nem em arquivo. Se o site reinicia, o que
estava na fila se perde e a pessoa pergunta de novo. Por isso o site precisa rodar com uma instância só.
"""
import secrets
import threading
import time

PROVIDERS = {"claude": "Claude Code", "codex": "Codex"}
MAX_ACTIVE = 5
EXPIRES_SECONDS = 600
# O coletor pergunta por tarefa sem parar, e cada pergunta espera até WAIT_SECONDS.
WAIT_SECONDS = 20
ONLINE_SECONDS = 45
ERRORS = {
    "login": "O login venceu no PC do coletor. Entre de novo por lá e repita a pergunta.",
    "limite": "O limite de uso da assinatura acabou. Tente mais tarde ou escolha outro provedor.",
    "tempo": "A resposta demorou demais e foi interrompida. Tente uma pergunta mais curta.",
    "falha": "O coletor não conseguiu responder. Tente de novo ou escolha outro provedor.",
}


class QueueFull(Exception):
    pass


class Queue:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._changed = threading.Condition()
        self._tasks = {}
        self._seen = {}

    def _drop_expired(self):
        now = self._clock()
        for key in [key for key, task in self._tasks.items() if now - task["created"] >= EXPIRES_SECONDS]:
            del self._tasks[key]

    def online(self):
        """Provedores que o coletor ofereceu há pouco."""
        with self._changed:
            now = self._clock()
            return [name for name in PROVIDERS if now - self._seen.get(name, -ONLINE_SECONDS) < ONLINE_SECONDS]

    def add(self, provider, instructions, prompt, finish):
        """`finish` transforma o texto do coletor na resposta do site, já com as citações conferidas."""
        with self._changed:
            self._drop_expired()
            if sum(task["status"] in ("queued", "running") for task in self._tasks.values()) >= MAX_ACTIVE:
                raise QueueFull
            key = secrets.token_urlsafe(18)
            self._tasks[key] = {"provider": provider, "instructions": instructions, "input": prompt,
                                "finish": finish, "status": "queued", "created": self._clock(), "result": None}
            self._changed.notify_all()
            return key

    def state(self, key):
        """(situação, resultado), ou None se a tarefa não existe ou venceu."""
        with self._changed:
            self._drop_expired()
            task = self._tasks.get(key)
            return task and (task["status"], task["result"])

    def claim(self, providers, wait=WAIT_SECONDS):
        """Próxima tarefa para um destes provedores, esperando até `wait` segundos por uma."""
        deadline = time.monotonic() + wait
        with self._changed:
            while True:
                for name in providers:
                    self._seen[name] = self._clock()
                self._drop_expired()
                for key, task in self._tasks.items():
                    if task["status"] == "queued" and task["provider"] in providers:
                        task["status"] = "running"
                        # Enquanto responde, o coletor não pergunta: conta como ligado até a tarefa vencer.
                        self._seen[task["provider"]] = task["created"] + EXPIRES_SECONDS - ONLINE_SECONDS
                        return {"id": key, **{name: task[name] for name in ("provider", "instructions", "input")}}
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                self._changed.wait(left)

    def finish(self, key, answer=None, error=None):
        """Guarda a resposta ou o motivo da falha. False se a tarefa venceu ou já foi respondida."""
        with self._changed:
            self._drop_expired()
            task = self._tasks.get(key)
            if not task or task["status"] != "running":
                return False
            task["status"] = "checking"
            self._seen[task["provider"]] = self._clock()
        # A conferência das citações consulta o banco: fora da trava, para não parar a fila.
        try:
            result = ("error", ERRORS[error]) if error else ("done", task["finish"](answer))
        except Exception:
            result = ("error", ERRORS["falha"])
            raise
        finally:
            with self._changed:
                task["status"], task["result"] = result
                task["instructions"] = task["input"] = task["finish"] = None
        return True


queue = Queue()
