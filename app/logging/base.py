import loguru, sys, inspect
from functools import partial, wraps
from datetime import time
from pathlib import Path
import time as clock
from typing import Literal
from app.logging.paths import LogPaths

LOG_ROTATION_BYTES = 10_000_000


def rotate_by_size(message, file) -> bool:
    # Loguru's built-in size check measures the incoming message in characters.
    file.seek(0, 2)
    size = file.tell()
    return size > 0 and size + len(message.encode('utf-8')) > LOG_ROTATION_BYTES


def retain_logs(directory: Path, stem: str, days: int, archives: list[str]) -> None:
    cutoff = clock.time() - days * 86_400
    date = '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    legacy_name = f'{stem}_{date}'
    legacy_patterns = (
        f'{legacy_name}.log',
        f'{legacy_name}.*.log',
        f'{legacy_name}.log.zip',
        f'{legacy_name}.*.log.zip',
    )
    candidates = {Path(archive) for archive in archives}
    for pattern in legacy_patterns:
        candidates.update(directory.glob(pattern))

    for path in candidates:
        try:
            if not path.is_symlink() and path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        except FileNotFoundError:
            continue


def at_least(minimum: int):
    return lambda record: record['level'].no >= minimum


def only_levels(*names: str):
    return lambda record: record['level'].name in names


class BotLog:
    def __init__(self, terminal_level: Literal['trace', 'debug', 'info', 'success', 'warning', 'error', 'critical'] = 'debug'):
        self.terminal_level = terminal_level.upper()
        self.loguru = loguru
        self.logger = self.loguru.logger
        self.log_format = """{level.icon}  | <green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level}</level> | <cyan>{message}</cyan> | <blue>[{extra}]</blue>"""
        self.levels = self.create_levels()
        self.sinks = self.handlers()
        self.create_handlers()

    def handlers(self):
        debug_level = self.logger.level('DEBUG').no
        terminal_level = self.logger.level(self.terminal_level).no
        handlers = [
            {
                'sink': sys.stderr,
                'level': self.terminal_level,
                'filter': at_least(terminal_level),
                'format': self.log_format,
                'enqueue': True,
            },
        ]
        handlers.extend(
            self.file_handler(LogPaths.base, name, level, level_filter, days)
            for name, level, level_filter, days in (
                ('api', 'DEBUG', at_least(debug_level), 7),
                ('query', 'QUERY', only_levels('QUERY'), 7),
                ('warning', 'WARNING', only_levels('WARNING'), 30),
                ('error', 'ERROR', only_levels('ERROR', 'CRITICAL'), 30),
                ('trace', 'TRACE', only_levels('TRACE'), 3),
            )
        )
        return handlers

    def file_handler(self, directory, name, level, level_filter, retention_days):
        directory = Path(directory).resolve()
        # Loguru interprets braces in sink paths as format fields.
        sink = str(directory / f'{name}.log').replace('{', '{{').replace('}', '}}')
        return {
            'sink': sink,
            'level': level,
            'filter': level_filter,
            'format': self.log_format,
            'enqueue': True,
            'catch': True,
            'serialize': True,
            'encoding': 'utf-8',
            'newline': '\n',
            'rotation': rotate_by_size,
            'retention': partial(retain_logs, directory, name, retention_days),
            'compression': 'zip',
        }

    def create_handlers(self):
        self.logger.remove()
        id_handlers = []
        for handler in self.sinks:
            l = self.logger.add(**handler)
            id_handlers.append(l)
        return self


    def create_levels(self):
        self.base_handlers = self.create_levels_base()
        return self.base_handlers

    def create_levels_base(self):
        return [
            self.logger.level("QUERY", no=15, color="<blue>", icon="✉️"),
            self.logger.level("API START", no=16, color="<white>", icon="🏁"),
            self.logger.level("API STOP", no=17, color="<white>", icon="🛑")
            ]

    def decor(self, timer: bool = False, arg: bool = False, logger_kwargs: dict = {}):
        def decorator(func):
            is_async = inspect.iscoroutinefunction(func)
            logger = self.logger.bind(**logger_kwargs, module=func.__module__)
            
            if is_async:
                @wraps(func)
                async def async_wrapped(*args, **kwargs):
                    start_time = time()
                    try:

                        result = await func(*args, **kwargs)
                        end_time = time()

                        log_method = logger.debug if timer else logger.trace
                        log_method(f"Функция {func.__name__} выполнена за {end_time - start_time}")
                        log_method = logger.debug if arg else logger.trace
                        log_method(f"args: {args}, kwargs: {kwargs}")
                        return result
                    except Exception as e:
                        logger.exception(e)
                        raise
                return async_wrapped
            else:
                @wraps(func)
                def sync_wrapped(*args, **kwargs):
                    start_time = time()
                    try:
                        result = func(*args, **kwargs)
                        end_time = time()

                        log_method = logger.debug if timer else logger.trace
                        log_method(f"Функция {func.__name__} выполнена за {end_time - start_time}")
                        log_method = logger.debug if arg else logger.trace
                        log_method(f"args: {args}, kwargs: {kwargs}")
                        return result
                    except Exception as e:
                        logger.exception(e)
                        raise
                return sync_wrapped
        return decorator

    def bind(self, **kwargs):
        self.logger = self.logger.bind(**kwargs)
        return self

    def query(self, url: str, method: str, status_code: int, **kwargs):
        self.logger.log('QUERY', f'{method} {url} {status_code}', **kwargs)

    def start(self, **kwargs):
        self.logger.log('API START', f'API запущен', **kwargs)

    def stop(self, **kwargs):
        self.logger.log('API STOP', f'API останавливается', **kwargs)
        
botlog = BotLog()
log = botlog.logger

class BotLogger(BotLog):
    def __init__(self, logger = loguru.logger):
        self.loguru = loguru
        self.logger = logger