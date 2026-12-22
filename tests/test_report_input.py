import json
import unittest
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from ripe.atlas.tools.commands.report import Command
from ripe.atlas.tools.exceptions import RipeAtlasToolsException
from ripe.atlas.tools.filters import Probe, SaganSet


class TestReportInput(unittest.TestCase):
    def read_stdin(self, text):
        # Reading input does not require CLI initialization or API calls.
        command = SimpleNamespace()
        with patch("sys.stdin", StringIO(text)):
            results, sample = Command._get_results_from_file(command, False)
            return list(results), sample

    def test_leading_blank_lines(self):
        first = '{"prb_id": 1}'
        second = '{"prb_id": 2}'
        results, sample = self.read_stdin("\n  \t\n" + first + "\n" + second + "\n")
        self.assertEqual(json.loads(sample), json.loads(first))
        self.assertEqual(
            [json.loads(line) for line in results],
            [{"prb_id": 1}, {"prb_id": 2}],
        )

    def test_normal_input(self):
        records = [{"prb_id": 1}, {"prb_id": 2}]
        results, sample = self.read_stdin(json.dumps(records))
        self.assertEqual(results, records)
        self.assertEqual(sample, records[0])
        lines = [json.dumps(record) for record in records]
        results, sample = self.read_stdin("\n".join(lines))
        self.assertEqual([json.loads(line) for line in results], records)
        self.assertEqual(json.loads(sample), records[0])

    def test_whitespace_before_json_array(self):
        records = [{"prb_id": 1}, {"prb_id": 2}]
        results, sample = self.read_stdin("\n  " + json.dumps(records))
        self.assertEqual(results, records)
        self.assertEqual(sample, records[0])

    def test_empty_input(self):
        for text in ("", "\n \t\n", "[]", "\n  []\n"):
            with self.subTest(text=text):
                with self.assertRaises(RipeAtlasToolsException):
                    self.read_stdin(text)

    def test_blank_lines_do_not_truncate_results(self):
        records = [
            {
                "prb_id": probe_id, "msm_id": 1000192, "fw": 4700,
                "type": "ping", "timestamp": 1445025400,
                "result": [{"rtt": 1.0}], "sent": 1, "rcvd": 1,
            }
            for probe_id in (1, 2, 3)
        ]
        lines = [
            "\n",
            json.dumps(records[0]) + "\n",
            "\n",
            json.dumps(records[1]) + "\n",
            " \t\n",
            json.dumps(records[2]),
            "\n",
        ]
        input_stream = "".join(lines)

        # Real parser and probe attachment; only the external API lookup is
        # replaced, so the regression is deterministic and requires no network.
        def get_probes(ids):
            return [SimpleNamespace(id=probe_id) for probe_id in set(ids)]

        command = SimpleNamespace()
        with patch("sys.stdin", StringIO(input_stream)):
            results, sample = Command._get_results_from_file(command, False)
            self.assertEqual(json.loads(sample), records[0])
            with patch.object(Probe, "get_many", side_effect=get_probes):
                parsed = list(SaganSet(iterable=results))

        self.assertEqual([result.probe_id for result in parsed], [1, 2, 3])
        self.assertEqual([result.probe.id for result in parsed], [1, 2, 3])
        self.assertEqual([result.rtt_median for result in parsed], [1.0] * 3)

    def test_blank_lines_between_records(self):
        records = [
            {
                "prb_id": probe_id, "msm_id": 1000192, "fw": 4700,
                "type": "ping", "timestamp": 1445025400,
                "result": [],
            }
            for probe_id in (1, 2)
        ]
        lines = [json.dumps(records[0]), "  \t", json.dumps(records[1])]
        with patch.object(
            Probe, "get_many", side_effect=lambda ids: [
                SimpleNamespace(id=probe_id) for probe_id in ids
            ],
        ):
            parsed = list(SaganSet(iterable=lines))
        self.assertEqual([result.probe_id for result in parsed], [1, 2])
