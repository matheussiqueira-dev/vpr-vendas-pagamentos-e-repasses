from pathlib import PureWindowsPath
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import store
from .models import Batch, CaseDetail, Imported, Page, Reason, Review
from .parsing import MAX_BYTES, InvalidFile, fingerprint, parse_batch
from .reconciliation import Kind, reconcile

app = FastAPI(title="Conciliação de vendas e repasses", docs_url=None, redoc_url=None)
REQUEST_LIMIT = 3 * MAX_BYTES + 64 * 1024
PageNumber = Annotated[int, Query(ge=1, le=2147483647)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def error(status, code, message, **location):
    return JSONResponse(
        {"detail": {"code": code, "message": message, **location}}, status
    )


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        if "origin" in request.headers:
            return await error(403, "LOCAL_ONLY", "Use a interface local.")(
                scope, receive, send
            )
        limit = REQUEST_LIMIT if request.url.path.rstrip("/") == "/api/lotes" else 16384
        too_large = error(
            413, "REQUEST_SIZE", "A requisição excede o limite permitido."
        )
        if int(request.headers.get("content-length", "0")) > limit:
            return await too_large(scope, receive, send)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                return await too_large(scope, receive, send)
            body.extend(chunk)

        async def replay():
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(BodyLimit)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "api"],
    www_redirect=False,
)


@app.exception_handler(InvalidFile)
async def invalid_file(request, exc):
    return error(413 if exc.detail["code"] == "FILE_SIZE" else 422, **exc.detail)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    field = str(exc.errors()[0]["loc"][-1])
    message = (
        "Informe uma justificativa com 1 a 1.000 caracteres."
        if field == "reason"
        else "Confira os parâmetros e os três arquivos."
    )
    return error(422, "INVALID_INPUT", message, field=field)


@app.exception_handler(store.NotFound)
async def missing(request, exc):
    return error(404, "NOT_FOUND", "Recurso não encontrado neste lote.")


@app.exception_handler(store.AlreadyReviewed)
async def conflict(request, exc):
    return error(
        409, "CONFLICT", "Ocorrência já tratada. Recarregue para ver a revisão."
    )


@app.exception_handler(psycopg.Error)
async def database_error(request, exc):
    return error(503, "DATABASE", "Não foi possível concluir a operação no banco.")


async def check_parts(request: Request):
    form = await request.form()
    if len(form.multi_items()) != 3:
        raise InvalidFile("PARTS", "Envie exatamente um arquivo de cada origem.")


@app.post(
    "/api/lotes",
    dependencies=[Depends(check_parts)],
    status_code=201,
    responses={200: {"model": Imported}, 413: {"description": "Limite excedido"}},
)
def upload(
    response: Response,
    vendas: UploadFile,
    pagamentos: UploadFile,
    repasses: UploadFile,
) -> Imported:
    uploads = {"vendas": vendas, "pagamentos": pagamentos, "repasses": repasses}
    names = {}
    files = {}
    for key, upload_file in uploads.items():
        if upload_file.size is not None and upload_file.size > MAX_BYTES:
            raise InvalidFile("FILE_SIZE", "O arquivo excede 1 MiB.", key + ".csv")
        name = PureWindowsPath(upload_file.filename or "").name
        if not name.isprintable() or not 1 <= len(name) <= 255:
            raise InvalidFile("NAME", "Nome de arquivo inválido.", key + ".csv")
        names[key] = name
        files[key] = upload_file.file.read(MAX_BYTES + 1)
    rows = parse_batch(files)
    result = store.save_batch(fingerprint(files), names, rows, reconcile(rows))
    if result["reused"]:
        response.status_code = 200
    return Imported(**result)


@app.get("/api/lotes")
def list_batches(page: PageNumber = 1, size: PageSize = 10) -> Page[Batch]:
    return Page[Batch](**store.list_batches(page, size))


@app.get("/api/lotes/{batch_id}")
def batch(batch_id: int) -> Batch:
    return Batch(**store.batch(batch_id))


@app.get("/api/lotes/{batch_id}/casos")
def list_cases(
    batch_id: int,
    page: PageNumber = 1,
    size: PageSize = 10,
    kind: Kind | None = None,
    state: Literal["open", "reviewed"] | None = None,
    q: Annotated[str, Query(max_length=120, pattern=r"^[^\x00]*$")] = "",
) -> Page[CaseDetail]:
    return Page[CaseDetail](**store.list_cases(batch_id, page, size, kind, state, q))


@app.get("/api/lotes/{batch_id}/casos/{case_id}")
def case_detail(batch_id: int, case_id: int) -> CaseDetail:
    return CaseDetail(**store.case_detail(batch_id, case_id))


@app.post("/api/lotes/{batch_id}/ocorrencias/{occurrence_id}/tratar")
def review(batch_id: int, occurrence_id: int, body: Reason) -> Review:
    return Review(**store.review(batch_id, occurrence_id, body.reason))
