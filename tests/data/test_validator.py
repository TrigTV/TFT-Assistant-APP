import json
import unittest

from services.data.parser import parse_match
from services.data.validator import INVALID, VALID, WARNING, validate_match

from .samples import match_dict


def validate(data: dict, **kw):
    return validate_match(parse_match(json.dumps(data).encode()), **kw)


def codes(result) -> set[str]:
    return {i.code for i in result.issues}


class ValidatorTests(unittest.TestCase):
    def test_normal_match_is_valid(self):
        r = validate(match_dict("NA1_100"), expected_match_id="NA1_100")
        self.assertEqual((r.status, r.issues), (VALID, []))

    def test_match_id_must_match_filename(self):
        r = validate(match_dict("NA1_100"), expected_match_id="NA1_999")
        self.assertEqual((r.status, codes(r)), (INVALID, {"match_id_mismatch"}))

    def test_checksum_must_match_collection_record(self):
        r = validate(match_dict("NA1_100"), expected_sha256="0" * 64)
        self.assertEqual((r.status, codes(r)), (INVALID, {"checksum_mismatch"}))

    def test_missing_participants(self):
        d = match_dict()
        d["info"]["participants"] = []
        self.assertEqual(codes(validate(d)), {"no_participants"})

    def test_duplicate_puuid_is_invalid_but_bots_are_a_warning(self):
        d = match_dict()
        d["info"]["participants"][1]["puuid"] = "puuid-0"
        self.assertEqual((validate(d).status, codes(validate(d))), (INVALID, {"duplicate_puuid"}))

        d = match_dict()
        for p in d["info"]["participants"][4:]:
            p["puuid"] = "BOT"
        r = validate(d)
        self.assertEqual((r.status, codes(r)), (WARNING, {"bots"}))
        self.assertIn("4 bot", r.warnings[0].message)

    def test_placement_bounds(self):
        for bad in (0, 9, None, "1", True):
            d = match_dict()
            d["info"]["participants"][0]["placement"] = bad
            with self.subTest(placement=bad):
                self.assertEqual(validate(d).status, INVALID)
        d = match_dict()
        d["info"]["participants"][1]["placement"] = 1
        self.assertEqual(codes(validate(d)), {"shared_placement"})

    def test_unusual_lobby_and_unknown_queue_are_warnings(self):
        d = match_dict(players=1)
        d["info"]["queue_id"] = 1220
        r = validate(d)
        self.assertEqual((r.status, codes(r)), (WARNING, {"participant_count", "unknown_queue"}))

    def test_missing_optional_field_is_fine(self):
        d = match_dict()
        for p in d["info"]["participants"]:
            del p["augments"], p["companion"], p["time_eliminated"]
        del d["info"]["game_length"]
        self.assertEqual(validate(d).status, VALID)

    def test_unknown_fields_warn_once_per_kind(self):
        d = match_dict()
        d["info"]["new_info_field"] = 1
        for p in d["info"]["participants"]:
            for u in p["units"]:
                u["skin"] = "x"
        r = validate(d)
        self.assertEqual(r.status, WARNING)
        self.assertEqual(sorted(i.message for i in r.issues),
                         ["info has new field(s): new_info_field", "unit has new field(s): skin"])

    def test_unknown_items_and_traits_are_valid(self):
        d = match_dict()
        d["info"]["participants"][0]["units"][0]["itemNames"] = ["TFT99_Item_NeverSeenBefore"]
        d["info"]["participants"][0]["traits"][0]["name"] = "TFT99_NewTrait"
        self.assertEqual(validate(d).status, VALID)

    def test_wrong_types_and_missing_ids_are_invalid(self):
        mutations = {
            "level as text": lambda d: d["info"]["participants"][0].__setitem__("level", "9"),
            "unit without id": lambda d: d["info"]["participants"][0]["units"][0].pop("character_id"),
            "trait without name": lambda d: d["info"]["participants"][0]["traits"][0].pop("name"),
            "item not a string": lambda d: d["info"]["participants"][1]["units"][1].__setitem__("itemNames", [3]),
            "units not a list": lambda d: d["info"]["participants"][0].__setitem__("units", None),
            "no game_datetime": lambda d: d["info"].pop("game_datetime"),
            "duplicate trait": lambda d: d["info"]["participants"][0]["traits"].append(
                dict(d["info"]["participants"][0]["traits"][0])),
        }
        for name, mutate in mutations.items():
            d = match_dict()
            mutate(d)
            with self.subTest(name):
                self.assertEqual(validate(d).status, INVALID)
