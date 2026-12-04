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
