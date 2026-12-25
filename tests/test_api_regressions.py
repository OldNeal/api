import asyncio
import json
import unittest

import httpx
from fastapi import FastAPI, Request
from clientele.http.fake_backend import FakeHTTPBackend
from clientele.http.response import Response

from app.api.midlwares import LogMidlware
from app.logic.base import BaseLogic, client


class ApiRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_middleware_passes_json_to_endpoint(self):
        app = FastAPI()
        app.add_middleware(LogMidlware)

        @app.post('/')
        async def endpoint(request: Request):
            return await request.json()

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as http:
            for value in ({}, {'is_admin': True}, [], None, 'text', 123, {'token': 'x', 'is_admin': 'bad'}):
                response = await http.post('/', content=json.dumps(value), headers={'content-type': 'application/json'})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), value)

    async def test_request_headers_are_isolated_including_health_check(self):
        backend = FakeHTTPBackend(Response(status_code=200, content=b'{"message":"ok","version":"1"}', headers={}))
        config = client.client.config
        original_backend = config.http_backend
        original_headers = config.headers
        config.http_backend = backend
        config.headers = {'custom': 'retained'}
        try:
            first = BaseLogic(request_id='first')
            second = BaseLogic(request_id='second')
            await asyncio.gather(first.client.main(), second.client.main(), BaseLogic.test_core_connect(logged=False))
            headers = [request['kwargs']['headers'] for request in backend.requests]
            self.assertEqual([h.get('request_id') for h in headers], ['first', 'second', None])
            self.assertTrue(all(h['platform'] == 'api' and h['custom'] == 'retained' for h in headers))
            self.assertEqual(config.headers, {'custom': 'retained'})
            self.assertEqual(config.timeout, 10)
        finally:
            config.http_backend = original_backend
            config.headers = original_headers


if __name__ == '__main__':
    unittest.main()
