import io
import json
import unittest
import urllib.request
from unittest.mock import Mock,patch
from sc_copilot.core import NoRedirect
from sc_copilot.market import fetch_prices
from sc_copilot.release import check_release
from sc_copilot.acquisition import download_snapshot,model_readiness

class NetworkBoundaryTests(unittest.TestCase):
    def test_market_proxy_disabled_and_redirects_rejected(self):
        opener=Mock()
        opener.open.return_value=io.BytesIO(b'{"status":"ok","data":[]}')
        with patch('sc_copilot.market.urllib.request.build_opener',return_value=opener) as build:
            self.assertEqual(fetch_prices('Gold'),[])
        self.assertTrue(any(isinstance(h,NoRedirect) for h in build.call_args.args))
        proxy=next(h for h in build.call_args.args if isinstance(h,urllib.request.ProxyHandler))
        self.assertEqual(proxy.proxies,{})
        req=opener.open.call_args.args[0]
        self.assertEqual(req.full_url,'https://api.uexcorp.uk/2.0/commodities_prices?commodity_name=Gold')

    def test_market_rejects_duplicate_and_nonfinite_json(self):
        for raw in (b'{"status":"ok","status":"ok","data":[]}',b'{"status":"ok","data":[NaN]}'):
            opener=Mock();opener.open.return_value=io.BytesIO(raw)
            with patch('sc_copilot.market.urllib.request.build_opener',return_value=opener):
                with self.assertRaises(ValueError):fetch_prices('Gold')

    def test_release_and_inventory_reject_duplicate_keys(self):
        opener=Mock();opener.open.return_value=io.BytesIO(b'{"tag_name":"v1.0.0","tag_name":"v2.0.0"}')
        with patch('sc_copilot.release.urllib.request.build_opener',return_value=opener):
            self.assertIn('unavailable',check_release())
        opener.open.return_value=io.BytesIO(b'{"models":[],"models":[{"name":"test"}]}')
        self.assertIn('unavailable',model_readiness('test',opener=opener))

    def test_snapshot_rejects_ambiguous_urls_before_network(self):
        opener=Mock()
        for url in ('https://@example.com/a.json','https://example.com:0/a.json','https://example.com:99999/a.json','https://example.com/a\n.json','https://example.com/a b.json','https://example.com/a\\b.json'):
            with self.assertRaises(ValueError):
                download_snapshot(None,url,'a'*64,opener=opener)
        opener.open.assert_not_called()
