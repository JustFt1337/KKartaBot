import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from kk.protocol import ALERTS, SCENES, wire


class Contract(unittest.TestCase):
    def test_wire_schema(self):
        spec = json.loads(
            (Path(__file__).parents[1] / "docs/Statistics-S1.openapi.json").read_text()
        )
        body = spec["paths"]["/kk/stats"]["post"]["requestBody"]["content"][
            "application/json"
        ]["schema"]
        validator = Draft202012Validator(dict(spec, **body))
        for k in (*SCENES, *ALERTS):
            validator.validate(json.loads(wire(k, 1797452400, 2)))
