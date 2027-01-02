"""API FastAPI e interface do Leis RAG."""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Header
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAIError
from pydantic import BaseModel, Field, model_validator

from .db import connection, init_db
from .fila_ia import PROVIDERS, QueueFull, queue
from .search import (answer_with_evidence, article_notices, collector_answer, collector_task, search,
                     semantic_status)
from .usage_guard import (ai_configured, authorize_collector_question, authorize_paid_ai, check_access,
                          check_collector, collector_configured, reserve_paid_query, web_configured)


log = logging.getLogger(__name__)


def drop_query_string(record):
    """A pergunta pode revelar um problema pessoal: o registro de acessos guarda só a rota."""
    if isinstance(record.args, tuple) and len(record.args) == 5:
        client, method, path, version, status = record.args
        record.args = (client, method, str(path).partition("?")[0], version, status)
    return True


logging.getLogger("uvicorn.access").addFilter(drop_query_string)


@asynccontextmanager
async def lifespan(_app):
    with connection() as conn:
        init_db(conn)
    yield


app = FastAPI(
    title="Leis RAG",
    description="Pesquisa jurídica com fontes auditáveis e RAG opcional.",
    version="0.1.0",
    lifespan=lifespan,
)


class SearchRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    sphere: str | None = None
    uf: str | None = Field(default=None, max_length=2)
    law_type: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=8, ge=1, le=20)


class AskRequest(SearchRequest):
    limit: int = Field(default=6, ge=1, le=12)
    research_mode: Literal["auto", "hybrid", "web", "acervo"] = "auto"
    provider: Literal["openai", "claude", "codex"] = "openai"


class CollectorPoll(BaseModel):
    providers: list[Literal["claude", "codex"]] = Field(min_length=1, max_length=2)


class CollectorResult(BaseModel):
    answer: str | None = Field(default=None, min_length=1, max_length=20000)
    # Só o código do motivo: a mensagem do programa pode trazer caminho ou conta do PC.
    error: Literal["login", "limite", "tempo", "falha"] | None = None

    @model_validator(mode="after")
    def one_of_them(self):
        if (self.answer is None) == (self.error is None):
            raise ValueError("Envie a resposta ou o erro, um dos dois.")
        if self.answer is not None and not self.answer.strip():
            raise ValueError("Resposta vazia.")
        return self


STATIC_DIR = Path(__file__).parent / "static"
app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")


@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    return FileResponse(
        STATIC_DIR / "brand-icon.svg", media_type="image/svg+xml"
    )


def html_page(name):
    """no-cache: o navegador pode guardar, mas pergunta ao servidor antes de usar. Sem isso, mostra versão antiga."""
    return FileResponse(STATIC_DIR / name, headers={"Cache-Control": "no-cache"})


@app.get("/")
def home():
    return html_page("index.html")


@app.get("/sobre", include_in_schema=False)
@app.get("/sobre/", include_in_schema=False)
def about():
    """Página de apresentação, metodologia e limites do projeto."""
    return html_page("sobre.html")


@app.get("/api/health")
def health():
    with connection() as conn:
        count = conn.execute("SELECT count(*) FROM laws").fetchone()[0]
    return {"status": "ok", "indexed_laws": count}


@app.get("/api/stats")
def stats():
    with connection() as conn:
        laws = conn.execute("SELECT count(*) FROM laws").fetchone()[0]
        passages = conn.execute("SELECT count(*) FROM passages").fetchone()[0]
    return {"laws": laws, "passages": passages, "semantic_search": semantic_status()}


@app.get("/api/capabilities")
def capabilities():
    """Informa capacidades sem revelar chaves ou senhas do provedor."""
    ai = ai_configured()
    return {
        "ai_available": ai,
        "ai_requires_access_code": ai,
        "official_web_search_available": web_configured(),
        "external_research_available": web_configured(),
        "editorial_guides_available": True,
        "default_research_mode": "auto",
        # Só se existe. Se o PC do dono está ligado agora, só quem tem o código fica sabendo.
        "collector_available": collector_configured(),
    }


@app.get("/api/filter-options")
def filter_options():
    """Oferece tipos de norma realmente presentes na base indexada."""
    with connection() as conn:
        rows = conn.execute("""
            SELECT btrim(law_type) AS value, count(*) AS count
            FROM laws
            WHERE law_type IS NOT NULL AND btrim(law_type) <> ''
            GROUP BY btrim(law_type)
            ORDER BY count(*) DESC, btrim(law_type) ASC
            LIMIT 200
        """).fetchall()
    return {
        "law_types": [{"value": value, "count": count} for value, count in rows],
    }


@app.get("/api/search")
def search_api(
    q: str = Query(min_length=2, max_length=500),
    sphere: str | None = None,
    uf: str | None = Query(default=None, max_length=2),
    law_type: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=8, ge=1, le=20),
):
    items = search(q, sphere=sphere, uf=uf, law_type=law_type, limit=limit)
    notices = article_notices(q, sphere=sphere, uf=uf, law_type=law_type)
    return {"query": q, "count": len(items), "sources": items, "article_notices": notices}


@app.post("/api/search")
def search_in_body(body: SearchRequest):
    """A mesma busca, sem a pergunta no endereço, que fica em registros no caminho. É a que a tela usa."""
    return search_api(body.question, body.sphere, body.uf, body.law_type, body.limit)


def ask_collector(body, request, access_token):
    """Põe a pergunta na fila do coletor. Nunca cai na API paga se ele não puder responder."""
    authorize_collector_question(request, access_token)
    if body.research_mode != "acervo":
        raise HTTPException(status_code=422, detail="O coletor responde só no modo Só documentos.")
    name = PROVIDERS[body.provider]
    if body.provider not in queue.online():
        raise HTTPException(
            status_code=503,
            detail=f"O coletor com {name} está desligado. Ligue-o no PC ou escolha a API da OpenAI.",
        )
    filters = {"sphere": body.sphere, "uf": body.uf, "law_type": body.law_type}
    sources = search(body.question, **filters, limit=body.limit)
    base = {"question": body.question, "sources": sources,
            "article_notices": article_notices(body.question, **filters)}
    if not sources:
        return {**base, **answer_with_evidence(body.question, [], research_mode="acervo", allow_ai=False)}
    try:
        task_id = queue.add(body.provider, *collector_task(body.question, sources), lambda answer: {
            **base, **collector_answer(answer, sources), "answered_by": name})
    except QueueFull as exc:
        raise HTTPException(status_code=429, detail="Há perguntas demais na fila do coletor. Tente em instantes.") from exc
    return JSONResponse({"task_id": task_id, "status": "queued"}, status_code=202)


@app.get("/api/ask/{task_id}")
def ask_result(task_id: str, request: Request, access_token: str | None = Header(default=None, alias="X-Leis-Access-Token")):
    check_access(request, access_token)
    found = queue.state(task_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Esta pergunta venceu ou o site reiniciou. Pergunte de novo.")
    status, result = found
    if status == "error":
        raise HTTPException(status_code=502, detail=result)
    return result if status == "done" else JSONResponse({"task_id": task_id, "status": status}, status_code=202)


@app.get("/api/collector/status")
def collector_status(request: Request, access_token: str | None = Header(default=None, alias="X-Leis-Access-Token")):
    check_access(request, access_token)
    return {"online": queue.online()}


@app.post("/api/collector/next")
def collector_next(body: CollectorPoll, authorization: str | None = Header(default=None)):
    """O coletor espera aqui por uma pergunta; sem nenhuma, volta vazio e ele pergunta de novo."""
    check_collector(authorization)
    return {"task": queue.claim(body.providers)}


@app.post("/api/collector/tasks/{task_id}")
def collector_result(task_id: str, body: CollectorResult, authorization: str | None = Header(default=None)):
    check_collector(authorization)
    if not queue.finish(task_id, answer=body.answer, error=body.error):
        raise HTTPException(status_code=409, detail="A tarefa venceu ou já foi respondida.")
    return {"status": "ok"}


@app.post("/api/ask")
def ask_api(
    body: AskRequest,
    request: Request,
    access_token: str | None = Header(default=None, alias="X-Leis-Access-Token"),
):
    if body.provider != "openai":
        return ask_collector(body, request, access_token)
    # Nunca chamar o provedor pago sem as duas credenciais de backend.
    # Caso o serviço não esteja configurado, guias gratuitos continuam
    # funcionando de forma transparente, sem simular pesquisa ao vivo.
    can_use_ai = ai_configured()
    if can_use_ai:
        authorize_paid_ai(request, access_token)

    sources = [] if body.research_mode == "web" else search(
        body.question, sphere=body.sphere, uf=body.uf,
        law_type=body.law_type, limit=body.limit,
    )
    notices = [] if body.research_mode == "web" else article_notices(
        body.question, sphere=body.sphere, uf=body.uf, law_type=body.law_type,
    )
    try:
        evidence = answer_with_evidence(
            body.question, sources, research_mode=body.research_mode,
            allow_ai=can_use_ai, before_ai=reserve_paid_query,
        )
    except OpenAIError as exc:
        # Só tipo e códigos: a mensagem do provedor pode repetir a pergunta ou parte da chave.
        log.error("Falha no provedor de IA: %s, status %s, código %s, modo %s", type(exc).__name__,
                  getattr(exc, "status_code", None), getattr(exc, "code", None), body.research_mode)
        raise HTTPException(
            status_code=502,
            detail="Não foi possível consultar o provedor de IA. A pesquisa segue disponível.",
        ) from exc
    return {"question": body.question, "sources": sources, "article_notices": notices, **evidence}
