import json
import unittest

from services.data.parser import ParseError, parse_match, sha256

from .samples import match_bytes, match_dict


class ParserTests(unittest.TestCase):
    def test_normal_match(self):
        raw = match_bytes("NA1_100")
        m = parse_match(raw)
        self.assertEqual(m.match_id, "NA1_100")
        self.assertEqual(len(m.participants), 8)
        self.assertEqual((m.raw_sha256, m.size), (sha256(raw), len(raw)))

    def test_rejects_unusable_shapes(self):
        cases = {
            b"{not json": "invalid JSON",
            b"\xff\xfe": "invalid JSON",
            b"[]": "not a JSON object",
            b'{"info": {"participants": []}}': "metadata is missing",
            b'{"metadata": {"match_id": "NA1_1"}}': "info is missing",
            b'{"metadata": {}, "info": {"participants": []}}': "match_id is missing",
            b'{"metadata": {"match_id": "NA1_1"}, "info": {"participants": {}}}': "not a list",
        }
        for raw, message in cases.items():
            with self.subTest(raw=raw), self.assertRaisesRegex(ParseError, message):
                parse_match(raw)

    def test_does_not_modify_the_data(self):
        original = match_dict("NA1_100")
        self.assertEqual(parse_match(json.dumps(original).encode()).data, original)
