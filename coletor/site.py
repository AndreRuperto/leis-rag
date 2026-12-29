"""Conversa com o site. O token só vai para o endereço escolhido, nunca atrás de um redirecionamento."""
import json
import urllib.error
import urllib.parse
import urllib.request


class Refused(Exception):
    """O site recusou o token: tentar de novo não resolve."""


class Unavailable(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class Site:
    def __init__(self, url, token):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("O endereço do site precisa começar com https.")
        self.url, self._token = url.rstrip("/"), token

    def _call(self, path, body=None, timeout=35):
        headers = {"User-Agent": "leis-rag-coletor"}
        if body is not None:
            headers |= {"Content-Type": "application/json", "Authorization": f"Bearer {self._token}"}
        request = urllib.request.Request(self.url + path, headers=headers,
                                         data=None if body is None else json.dumps(body).encode("utf-8"))
        try:
            with _OPENER.open(request, timeout=timeout) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code == 403:
                raise Refused from None
            if exc.code == 409:
                return 409, None
            raise Unavailable(f"o site respondeu {exc.code}") from None
        except (OSError, ValueError) as exc:
            raise Unavailable(type(exc).__name__) from None

    def configured(self):
        return self._call("/api/capabilities")[1].get("collector_available") is True

    def check_token(self):
        """Entrega para uma tarefa que não existe: 409 prova que o token vale, sem pegar pergunta de ninguém."""
        return self._call("/api/collector/tasks/verificacao", {"error": "falha"})[0] == 409

    def next_task(self):
        return self._call("/api/collector/next", {"providers": ["claude"]})[1]["task"]

    def deliver(self, task_id, **result):
        """False se a tarefa venceu ou já tinha resposta."""
        return self._call("/api/collector/tasks/" + urllib.parse.quote(task_id, safe=""), result)[0] == 200
