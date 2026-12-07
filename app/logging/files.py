from pathlib import Path

from fastapi import HTTPException

from app.logging.paths import LogPaths


class LogFiles:
    @staticmethod
    def get_by_name(category: str, name: str) -> Path:
        location = LogPaths.get(category)
        if location is None:
            raise HTTPException(status_code=404, detail='Категория логов не найдена')

        if not name or any(char in name for char in ('/', '\\', ':', '\x00')):
            raise HTTPException(status_code=404, detail='Файл лога не найден')

        root = Path(LogPaths.logs).resolve()
        directory = root / location.relative_to(LogPaths.logs)
        file = directory / name
        if (
            not file.name.lower().endswith(('.log', '.log.zip'))
            or directory.resolve() != directory
            or file.is_symlink()
            or not file.is_file()
        ):
            raise HTTPException(status_code=404, detail='Файл лога не найден')
        return file

    @classmethod
    def get_by_mask(cls, mask_type: str) -> list[Path]:
        prefixes = (f'{mask_type}_', f'{mask_type}.')
        return [file for file in cls.get_all() if file.name.startswith(prefixes)]

    @classmethod
    def get_by_type(cls, category: str) -> list[Path]:
        directory = LogPaths.get(category)
        if directory is None:
            raise HTTPException(status_code=404, detail='Категория логов не найдена')

        directory = Path(directory)
        if directory.resolve() != Path(LogPaths.logs).resolve() / directory.relative_to(LogPaths.logs):
            return []

        if not directory.is_dir():
            return []

        return sorted(
            file for file in directory.iterdir()
            if file.name.lower().endswith(('.log', '.log.zip'))
            and not file.is_symlink()
            and file.is_file()
        )

    @classmethod
    def get_all(cls) -> list[Path]:
        return [file for category in LogPaths.categories for file in cls.get_by_type(category)]
