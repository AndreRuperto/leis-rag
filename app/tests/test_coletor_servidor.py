"""Pergunta respondida pelo coletor do dono: quem pode, o que expira e o que nunca chama a API paga."""
import threading

import pytest
from fastapi.testclient import TestClient

from app import fila_ia, main, usage_guard

CODE = {"X-Leis-Access-Token": "codigo-ficticio"}
WORKER = {"Authorization": "Bearer token-ficticio"}
SOURCE = {"title": "Lei nº 8.078 de 11/09/1990", "article": "Art. 49", "text": "Art. 49. Prazo de 7 dias.",
          "number": "8078", "date": "1990-09-11", "law_type": "Lei Ordinária"}
ASK = {"question": "posso devolver?", "research_mode": "acervo", "provider": "claude"}


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(main, "queue", fila_ia.Queue(clock))
    monkeypatch.setattr(fila_ia.Queue.claim, "__defaults__", (0,))
    monkeypatch.setenv("LEGAL_AI_ACCESS_TOKEN", "codigo-ficticio")
    monkeypatch.setenv("LEGAL_COLLECTOR_TOKEN", "token-ficticio")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("LEGAL_AI_RATE_PER_MIN", "30")
    usage_guard._BUCKETS.clear()
    usage_guard._WRONG.clear()
    monkeypatch.setattr(main, "search", lambda *a, **k: [SOURCE])
    monkeypatch.setattr(main, "article_notices", lambda *a, **k: [])

    def paid(*_args, **_kwargs):
        raise AssertionError("chamou a API paga")

    monkeypatch.setattr(main, "authorize_paid_ai", paid)
    return clock


@pytest.fixture
def client(clock):
    return TestClient(main.app)


def poll(client, *providers):
    return client.post("/api/collector/next", json={"providers": providers or ["claude"]}, headers=WORKER).json()["task"]


def ask(client, **changes):
    return client.post("/api/ask", json={**ASK, **changes}, headers=CODE)


def test_question_goes_to_the_collector_and_comes_back_checked(client):
    assert poll(client) is None
    queued = ask(client)
    assert queued.status_code == 202
    url = "/api/ask/" + queued.json()["task_id"]
    task = poll(client)
    assert task["provider"] == "claude" and "posso devolver?" in task["input"] and "Art. 49" in task["input"]
    assert client.get(url, headers=CODE).json()["status"] == "running"
    sent = client.post("/api/collector/tasks/" + task["id"], json={"answer": "Sim, em 7 dias [1]."}, headers=WORKER)
    assert sent.status_code == 200
    data = client.get(url, headers=CODE).json()
    assert data["answer"] == "Sim, em 7 dias [1]." and data["answered_by"] == "Claude Code"
    assert data["ai_generated"] is True and data["sources"] == [SOURCE]
    # Entregar de novo não troca a resposta.
    again = client.post("/api/collector/tasks/" + task["id"], json={"answer": "outra"}, headers=WORKER)
    assert again.status_code == 409 and client.get(url, headers=CODE).json() == data


def test_invented_citation_is_flagged(client):
    poll(client)
    url = "/api/ask/" + ask(client).json()["task_id"]
    task = poll(client)
    client.post("/api/collector/tasks/" + task["id"],
                json={"answer": "Veja o art. 999 da Lei nº 8.078/1990."}, headers=WORKER)
    data = client.get(url, headers=CODE).json()
    assert data["citation_check"]["status"] == "sem_apoio" and data["answer"].startswith("ATENÇÃO")


def test_every_door_needs_its_own_credential(client):
    poll(client)
    task_id = ask(client).json()["task_id"]
    for headers in ({}, {"X-Leis-Access-Token": "errado"}, WORKER):
        assert client.post("/api/ask", json=ASK, headers=headers).status_code == 403
        assert client.get("/api/ask/" + task_id, headers=headers).status_code == 403
        assert client.get("/api/collector/status", headers=headers).status_code == 403
    for headers in ({}, {"Authorization": "Bearer errado"}, {"Authorization": "Bearer codigo-ficticio"}, CODE):
        assert client.post("/api/collector/next", json={"providers": ["claude"]}, headers=headers).status_code == 403
        assert client.post("/api/collector/tasks/" + task_id, json={"answer": "x"}, headers=headers).status_code == 403


def test_collector_off_warns_and_never_uses_the_paid_api(client, clock):
    assert ask(client).status_code == 503
    poll(client)
    assert client.get("/api/collector/status", headers=CODE).json() == {"online": ["claude"]}
    assert ask(client, provider="codex").status_code == 503
    clock.now += fila_ia.ONLINE_SECONDS
    response = ask(client)
    assert response.status_code == 503 and "desligado" in response.json()["detail"]


def test_without_the_token_nothing_changes(client, monkeypatch):
    assert client.get("/api/capabilities").json()["collector_available"] is True
    monkeypatch.delenv("LEGAL_COLLECTOR_TOKEN")
    assert client.get("/api/capabilities").json()["collector_available"] is False
    assert ask(client).status_code == 503
    assert client.post("/api/collector/next", json={"providers": ["claude"]}, headers=WORKER).status_code == 403


def test_only_documents_mode(client):
    poll(client)
    for mode in ("auto", "web", "hybrid"):
        assert ask(client, research_mode=mode).status_code == 422


def test_queue_is_limited_and_expires(client, clock):
    poll(client)
    ids = [ask(client).json()["task_id"] for _ in range(fila_ia.MAX_ACTIVE)]
    assert ask(client).status_code == 429
    task = poll(client)
    clock.now += fila_ia.EXPIRES_SECONDS
    assert client.get("/api/ask/" + ids[0], headers=CODE).status_code == 404
    assert client.post("/api/collector/tasks/" + task["id"], json={"answer": "tarde"}, headers=WORKER).status_code == 409
    poll(client)
    assert ask(client).status_code == 202


def test_failure_shows_the_reason_and_nothing_from_the_pc(client):
    poll(client)
    url = "/api/ask/" + ask(client).json()["task_id"]
    path = "/api/collector/tasks/" + poll(client)["id"]
    for body in ({"error": "C:/Users/fulano"}, {}, {"answer": "x", "error": "login"}, {"answer": "  "}):
        assert client.post(path, json=body, headers=WORKER).status_code == 422
    client.post(path, json={"error": "login"}, headers=WORKER)
    response = client.get(url, headers=CODE)
    assert response.status_code == 502 and response.json()["detail"] == fila_ia.ERRORS["login"]


def test_waiting_collector_wakes_up_and_each_task_goes_out_once():
    queue = fila_ia.Queue()
    got = []
    waiting = [threading.Thread(target=lambda: got.append(queue.claim(["claude"], wait=1))) for _ in range(2)]
    for thread in waiting:
        thread.start()
    task_id = queue.add("claude", "i", "p", str)
    for thread in waiting:
        thread.join(5)
    assert sorted(item["id"] if item else "" for item in got) == ["", task_id]


def test_question_is_erased_after_the_answer():
    queue = fila_ia.Queue()
    task_id = queue.add("codex", "instruções", "pergunta pessoal", lambda answer: {"answer": answer})
    queue.claim(["codex"], wait=0)
    assert queue.finish(task_id, answer="ok")
    assert "pergunta pessoal" not in str(queue._tasks)


def test_screen_offers_the_collector_only_when_it_exists():
    html = (main.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert '<fieldset id="provider-switch" class="research-switch" hidden>' in html
    assert [f'name="provider" value="{name}"' in html for name in ("openai", *fila_ia.PROVIDERS)] == [True] * 3
    assert 'name="provider" value="openai" checked' in html
    assert 'collectorAvailable && checkedValue("research_mode") === "acervo"' in html
    assert "enviada à Anthropic" in html


def test_screen_reaches_the_collector_without_the_openai_key(tmp_path):
    """Roda o script da tela: sem a chave da OpenAI, o coletor ainda recebe a pergunta com o código."""
    import json
    import re
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js não instalado")
    html = (main.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    page = tmp_path / "tela.js"
    page.write_text(r"""
const radios = {research_mode: ["auto", "web", "acervo"], provider: ["openai", "claude", "codex"]}, all = {};
function el(id) {
  const listeners = {}, children = {};
  return {id, hidden: true, value: "", textContent: "", dataset: {}, style: {}, tabIndex: 0, disabled: false, checked: false,
    classList: {add() {}, remove() {}, toggle() {}, contains: () => false}, children: [], options: [],
    setAttribute() {}, removeAttribute() {}, getAttribute: () => null, focus() {}, append() {}, appendChild() {}, replaceChildren() {},
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); }, contains: () => false, scrollIntoView() {},
    fire(type) { return Promise.all((listeners[type] || []).map(fn => fn({preventDefault() {}, target: this, key: ""}))); },
    click() { return this.fire("click"); }, closest: s => children[s] ||= el(id + s), querySelector: s => children[s] ||= el(id + s), querySelectorAll: () => []};
}
const get = id => all[id] ||= el(id);
const inputs = Object.entries(radios).flatMap(([name, values]) => values.map((value, i) => Object.assign(get(name + value), {name, value, checked: i === 0})));
const sent = [];
globalThis.document = Object.assign(el("document"), {documentElement: el("html"), body: el("body"), getElementById: get, createElement: el,
  createTextNode: el, createElementNS: (_n, t) => el(t),
  querySelector(s) {
    const m = s.match(/name="(\w+)"\](?:\[value="(\w+)"\])?(:checked)?/);
    return m ? inputs.find(i => i.name === m[1] && (!m[2] || i.value === m[2]) && (!m[3] || i.checked)) : get(s);
  },
  querySelectorAll: s => s.includes('name="research_mode"') ? inputs : []});
globalThis.window = globalThis; globalThis.addEventListener = () => {}; globalThis.matchMedia = () => ({matches: false, addEventListener() {}});
globalThis.localStorage = {getItem: () => null, setItem() {}};
globalThis.fetch = async (url, options = {}) => {
  const caps = {ai_available: false, collector_available: true, editorial_guides_available: true, external_research_available: false};
  if (url === "/api/ask") sent.push({body: JSON.parse(options.body), code: options.headers["X-Leis-Access-Token"] || null});
  return {ok: url === "/api/capabilities", status: url === "/api/capabilities" ? 200 : 500, json: async () => url === "/api/capabilities" ? caps : {}};
};
const choose = id => { inputs.filter(i => i.name === get(id).name).forEach(i => i.checked = i === get(id)); return get(id).fire("change"); };
const wait = () => new Promise(r => setTimeout(r, 20));
const SCRIPT = require("fs").readFileSync(process.argv[2], "utf8");
(0, eval)(SCRIPT);
(async () => {
  await wait(); await get("tab-ask").click();
  const form = Object.values(all).find(e => e.id.includes("form")) ;
  const send = async () => { get("question").value = "posso devolver?"; await get(process.argv[3]).fire("submit"); await wait(); };
  const seen = {modes: !get("research-switch").hidden, freeCode: !get("ai-auth-panel").hidden};
  await send();
  await choose("research_modeacervo");
  Object.assign(seen, {providers: !get("provider-switch").hidden, openaiOff: get("provideropenai").disabled, code: !get("ai-auth-panel").hidden,
    privacy: !get("ai-privacy").hidden && get("ai-privacy").textContent.includes("Anthropic")});
  await send(); seen.beforeCode = sent.length;
  get("ai-access-code").value = "codigo"; await get("ai-unlock").click(); await send();
  console.log(JSON.stringify({...seen, sent}));
})();
""", encoding="utf-8")
    script = tmp_path / "site.js"
    script.write_text(re.findall(r"<script>(.*?)</script>", html, re.S)[0], encoding="utf-8")
    form = re.search(r'<form[^>]*id="([^"]+)"', html).group(1)
    run = subprocess.run([node, str(page), str(script), form], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert run.returncode == 0 and run.stdout, run.stderr
    seen = json.loads(run.stdout)
    free, asked = seen.pop("sent")
    # Os guias gratuitos seguem sem código; o código só é pedido quando o coletor vai responder.
    assert seen == {"modes": True, "freeCode": False, "providers": True, "openaiOff": True, "code": True,
                    "privacy": True, "beforeCode": 1}
    assert free["body"]["provider"] == "openai" and free["code"] is None
    assert asked["body"]["provider"] == "claude" and asked["body"]["research_mode"] == "acervo" and asked["code"] == "codigo"


@pytest.mark.parametrize("door", ["status", "answer", "question"])
def test_wrong_codes_are_blocked_in_every_door(client, monkeypatch, door):
    def knock(code):
        headers = {"X-Leis-Access-Token": code} if code else {}
        if door == "question":
            return client.post("/api/ask", json=ASK, headers=headers).status_code
        return client.get("/api/collector/status" if door == "status" else "/api/ask/x", headers=headers).status_code

    now = [1000.0]
    monkeypatch.setattr(usage_guard.time, "monotonic", lambda: now[0])
    assert [knock(None) for _ in range(8)] == [403] * 8   # sem código não é tentativa
    assert [knock(f"errado-{n}") for n in range(7)] == [403] * 5 + [429] * 2
    assert knock("codigo-ficticio") == 429
    assert client.get("/api/collector/status", headers=CODE).status_code == 429   # vale entre as portas
    now[0] += usage_guard._WRONG_WINDOW + 1
    assert knock("codigo-ficticio") not in (403, 429)


def test_block_is_per_visitor_and_ignores_forged_address_outside_railway(client, monkeypatch):
    def status(code, ip):
        headers = {"X-Leis-Access-Token": code, "X-Real-IP": ip}
        return client.get("/api/collector/status", headers=headers).status_code

    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    assert [status("errado", f"10.0.0.{n}") for n in range(6)] == [403] * 5 + [429]
    usage_guard._WRONG.clear()
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "x")
    assert [status("errado", "10.0.0.1") for _ in range(6)] == [403] * 5 + [429]
    assert status("codigo-ficticio", "10.0.0.2") == 200
