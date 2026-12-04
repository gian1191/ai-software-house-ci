import io
import json
import unittest
import urllib.error
from unittest import mock

from tools import imagegen


class Resp:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.data


def jpeg_b64():
    import base64
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(out, format="JPEG")
    return base64.b64encode(out.getvalue()).decode()


class GatewayRetryTest(unittest.TestCase):
    def test_aspetta_e_riprova_su_429(self):
        err = urllib.error.HTTPError("u", 429, "Too Many", {"Retry-After": "1"}, None)
        ok = Resp(json.dumps({"data": [{"b64_json": jpeg_b64()}]}).encode())
        with mock.patch.dict("os.environ", {"FREELLMAPI_API_KEY": "k"}), \
                mock.patch("urllib.request.urlopen", side_effect=[err, ok]) as opened, \
                mock.patch("time.sleep") as slept:
            data = imagegen._from_gateway("porto", 64, 64, 10)
        self.assertTrue(data and data.startswith(b"\xff\xd8"))
        self.assertEqual(opened.call_count, 2)
        slept.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
