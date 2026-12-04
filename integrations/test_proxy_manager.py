import unittest, base64
from proxy_manager import parse_routes

class ProxyTests(unittest.TestCase):
    def test_plain_and_dd(self):
        raw=bytes.fromhex("dd"+"ab"*16)
        encoded=base64.urlsafe_b64encode(raw).decode().rstrip("=")
        text=f"https://t.me/proxy?server=Test.Example.&port=443&secret={encoded}\nhttps://t.me/proxy?server=test.example&port=443&secret={raw.hex()}"
        routes,skipped=parse_routes(text)
        self.assertEqual(len(routes),1)
        self.assertEqual(routes[0].mode,"dd")
        self.assertEqual(skipped["duplicate"],1)
    def test_unsupported(self):
        routes,skipped=parse_routes("https://t.me/proxy?server=test.example&port=443&secret=ee"+"a"*32+"6578616d706c65 https://t.me/webproxy?server=test.example&secret=abc")
        self.assertEqual(routes,[])
        self.assertEqual(skipped["fake_tls"],1)
        self.assertEqual(skipped["webproxy"],1)
    def test_invalid_and_plain(self):
        routes,skipped=parse_routes("https://t.me/proxy?server=test.example&port=0&secret=abc https://t.me/proxy?server=test.example&port=443&secret="+"ab"*16)
        self.assertEqual(len(routes),1)
        self.assertEqual(routes[0].mode,"plain")
        self.assertEqual(skipped["invalid"],1)

from unittest.mock import AsyncMock
from telethon import errors
from proxy_manager import ProxyPool, Route, route_failure

class FailoverTests(unittest.IsolatedAsyncioTestCase):
    def test_error_classification(self):
        self.assertTrue(route_failure(errors.BadRequestError(None,"CONNECTION_NOT_INITED")))
        self.assertFalse(route_failure(errors.BadRequestError(None,"API_ID_INVALID")))
        self.assertFalse(route_failure(errors.FloodError(None,"FLOOD_WAIT")))
    async def test_bad_request_tries_next_route(self):
        a=Route("one.example",443,"ab"*16,"plain")
        b=Route("two.example",443,"cd"*16,"plain")
        pool=ProxyPool([a,b],{"api_id":1,"api_hash":"a"*32},"unused")
        pool.rank=AsyncMock(return_value=[a,b])
        client=object()
        pool.open_one=AsyncMock(side_effect=[errors.BadRequestError(None,"CONNECTION_NOT_INITED"),(client,42)])
        self.assertIs(await pool.connect(),client)
        self.assertEqual(pool.active,b)
        self.assertIn(a,pool.cooldown)
    async def test_credentials_error_stops(self):
        a=Route("one.example",443,"ab"*16,"plain")
        pool=ProxyPool([a],{"api_id":1,"api_hash":"a"*32},"unused")
        pool.rank=AsyncMock(return_value=[a])
        pool.open_one=AsyncMock(side_effect=errors.BadRequestError(None,"API_ID_INVALID"))
        with self.assertRaises(errors.BadRequestError):
            await pool.connect()
