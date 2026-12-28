from app.logic.base import BaseLogic
from app.logic.utils import class_decor

@class_decor
class StatsLogic(BaseLogic):
    async def all(self):
        return await self.client.stats_all()

    async def sequence_beyonders(self, sequence: int, page: int, per_page: int):
        return await self.client.stats_sequence_beyonders(sequence, page=page, per_page=per_page)

    async def search_path(self, value: str, page: int | None = None):
        return await self.client.search_path(value, page=page)
