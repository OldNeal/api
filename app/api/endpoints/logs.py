from typing import Annotated, AsyncIterator
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import ValidationError
from starlette.background import BackgroundTask

from app.api.depends.admin import require_admin_token
from app.core.schemas import AnswerLogFileNames
from app.exception import get_exception_codes
from app.logging.files import LogFiles
from config import settings

logs_router = APIRouter(
    prefix='/logs',
    tags=['logs'],
    dependencies=[Depends(require_admin_token)],
    responses=get_exception_codes(types=['logs']) | {404: {'description': 'Категория или файл не найдены'}},
)
file_response = {
    200: {
        'content': {
            'text/plain': {'schema': {'type': 'string'}},
            'application/zip': {'schema': {'type': 'string', 'format': 'binary'}},
        },
    },
}
core_unavailable = {502: {'description': 'Core не вернул логи'}}
no_store = {'Cache-Control': 'no-store'}


async def core_logs_client() -> AsyncIterator[httpx.AsyncClient]:
    if not settings.CORE_URL:
        raise HTTPException(status_code=502, detail='Адрес Core не задан')
    async with httpx.AsyncClient(
        base_url=settings.CORE_URL,
        headers={'Authorization': f'Bearer {settings.ADMIN_TOKEN}', 'platform': 'api'},
        timeout=10,
        follow_redirects=False,
    ) as client:
        yield client


CoreLogsClient = Annotated[httpx.AsyncClient, Depends(core_logs_client)]


def check_core_response(response: httpx.Response) -> None:
    if response.status_code in (403, 404):
        detail = 'Нет доступа' if response.status_code == 403 else 'Категория или файл не найдены'
        raise HTTPException(status_code=response.status_code, detail=detail)
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail='Core не вернул логи')


def log_media_type(file_name: str) -> str:
    return 'application/zip' if file_name.lower().endswith('.log.zip') else 'text/plain'


@logs_router.get('/api/file/names', response_model=AnswerLogFileNames)
def api_logs_file_names(
    response: Response,
    mask: str | None = Query(None, description='Маска файла'),
    type: str | None = Query(None, description='Категория файла'),
):
    if mask:
        files = LogFiles.get_by_mask(mask)
    elif type:
        files = LogFiles.get_by_type(type)
    else:
        files = LogFiles.get_all()
    response.headers.update(no_store)
    return AnswerLogFileNames(names=[file.as_posix() for file in files])


@logs_router.get('/api/file/get/{category}/{file_name}', response_class=FileResponse, responses=file_response)
def api_logs_file_get(category: str, file_name: str):
    file = LogFiles.get_by_name(category, file_name)
    return FileResponse(file, filename=file.name, media_type=log_media_type(file.name), headers=no_store)


@logs_router.get('/core/file/names', response_model=AnswerLogFileNames, responses=core_unavailable)
async def core_logs_file_names(
    response: Response,
    client: CoreLogsClient,
    mask: str | None = Query(None, description='Маска файла'),
    type: str | None = Query(None, description='Категория файла'),
):
    params = {key: value for key, value in {'mask': mask, 'type': type}.items() if value is not None}
    try:
        upstream = await client.get('/logs/file/names', params=params)
        check_core_response(upstream)
        result = AnswerLogFileNames.model_validate_json(upstream.content)
    except (httpx.RequestError, httpx.InvalidURL, ValidationError):
        raise HTTPException(status_code=502, detail='Core не вернул логи') from None
    response.headers.update(no_store)
    return result


@logs_router.get(
    '/core/file/get/{category}/{file_name}',
    response_class=StreamingResponse,
    responses=file_response | core_unavailable,
)
async def core_logs_file_get(category: str, file_name: str, client: CoreLogsClient):
    if any(segment in ('.', '..') or '\\' in segment for segment in (category, file_name)):
        raise HTTPException(status_code=404, detail='Категория или файл не найдены')

    path = f'/logs/file/get/{quote(category, safe="")}/{quote(file_name, safe="")}'
    try:
        upstream = await client.send(client.build_request('GET', path), stream=True)
    except (httpx.RequestError, httpx.InvalidURL):
        raise HTTPException(status_code=502, detail='Core не вернул логи') from None
    try:
        check_core_response(upstream)
    except HTTPException:
        await upstream.aclose()
        raise

    headers = no_store.copy()
    for name in ('Content-Disposition', 'Content-Length', 'Content-Encoding'):
        if name in upstream.headers:
            headers[name] = upstream.headers[name]

    return StreamingResponse(
        upstream.aiter_raw(),
        media_type=log_media_type(file_name),
        headers=headers,
        background=BackgroundTask(upstream.aclose),
    )
