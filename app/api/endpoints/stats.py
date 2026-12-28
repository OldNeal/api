from fastapi import APIRouter, Path, Query, Request

from app.service.stats import StatsService
from app.validate.core import AnswerAllStats, AnswerSequenceBeyonders, BaseExceptionResponse

stats_router = APIRouter(prefix='/stats', tags=['stats'])

@stats_router.get('/all', response_model=AnswerAllStats)
async def stats_all(request: Request):
    return await StatsService(request_id=request.state.request_id).all()


@stats_router.get('/beyonders/{sequence}', response_model=AnswerSequenceBeyonders, responses={
    400: {'description': 'Ошибка валидации запроса или ошибка Core', 'model': BaseExceptionResponse},
})
async def stats_sequence_beyonders(
    request: Request,
    sequence: int = Path(ge=-1, le=9, description='Номер последовательности, −1 для Великих Древних'),
    page: int = Query(0, ge=0, description='Номер страницы'),
    per_page: int = Query(5, ge=1, le=50, description='Результатов на странице'),
):
    return await StatsService(request_id=request.state.request_id).sequence_beyonders(sequence, page, per_page)
