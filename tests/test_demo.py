import os
import subprocess
import sys
import unittest
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class DemoTest(unittest.TestCase):
    def test_demo_is_read_only(self):
        with subprocess.Popen(
            [sys.executable, "-m", "chatatlas", "demo"],
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
            stdout=subprocess.PIPE,
            text=True,
        ) as server:
            try:
                url = server.stdout.readline().strip()
                with urlopen(url, timeout=15) as result:
                    html = result.read().decode()
                self.assertIn("Die erste Sternennacht", html)
                self.assertNotIn('href="?import=1"', html)
                request = Request(
                    url.split("?")[0] + "import",
                    b"[]",
                    headers={
                        "Origin": "http://" + urlsplit(url).netloc,
                        "X-Export-Sizes": "[2]",
                    },
                )
                with self.assertRaises(HTTPError) as err:
                    urlopen(request, timeout=5)
                self.assertEqual(err.exception.code, 403)
                err.exception.close()
            finally:
                server.terminate()
