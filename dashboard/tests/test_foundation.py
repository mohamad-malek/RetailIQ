"""Schema validation, error messages, chart styling and theme colours."""

import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import charts, theme
from services import data_service
from services.data_service import DataError, validate_frame
from tests.helpers import PROJECT_ROOT


SCHEMA = {"Name": "text", "Value": "number"}


class SchemaValidation(unittest.TestCase):

    def assert_rejected(self, frame, fragment):
        with self.assertRaisesRegex(DataError, fragment):
            validate_frame(frame, "file.csv", SCHEMA)

    def test_problems_are_named(self):
        self.assert_rejected(pd.DataFrame({"Name": ["a"]}), "missing.*Value")
        self.assert_rejected(
            pd.DataFrame(columns=["Name", "Value"]), "no data rows"
        )
        self.assert_rejected(
            pd.DataFrame({"Name": ["a"], "Value": ["x"]}), "must be numeric"
        )
        self.assert_rejected(
            pd.DataFrame({"Name": ["a"], "Value": [None]}, dtype=object),
            "must be numeric",
        )
        self.assert_rejected(
            pd.DataFrame({"Name": [None], "Value": [1]}), "empty values"
        )


class BrokenFiles(unittest.TestCase):

    def setUp(self):
        st.cache_data.clear()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

        patcher = mock.patch.object(data_service, "TABLES_PATH", self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(st.cache_data.clear)

    def check(self, content, fragment):
        if content is not None:
            (self.folder / "model_comparison.csv").write_text(content)

        with self.assertRaisesRegex(DataError, fragment):
            data_service.load_model_results()

    def test_missing_file(self):
        self.check(None, "missing.*model_comparison.csv")

    def test_completely_empty_file(self):
        self.check("", "could not be read")

    def test_header_only_file(self):
        self.check("Model,MAE,RMSE,R2\n", "no data rows")

    def test_unexpected_schema(self):
        self.check("Model,Score\nA,1\n", "missing expected column")


class ChartStyling(unittest.TestCase):

    def test_settings_are_applied_before_the_figure_is_sent(self):
        sent = {}

        def capture(figure, **kwargs):
            sent.update(figure.to_plotly_json()["layout"])

        with mock.patch.object(charts.st, "plotly_chart", capture):
            charts.render_chart(go.Figure(go.Bar(y=[1])), key="t", height=222)

        self.assertEqual(sent["height"], 222)

        for axis in ("xaxis", "yaxis"):
            self.assertEqual(sent[axis]["gridcolor"], charts.GRID_COLOR)
            self.assertEqual(sent[axis]["tickfont"]["size"], charts.TICK_SIZE)
            self.assertGreaterEqual(charts.TICK_SIZE, 13)
            self.assertTrue(sent[axis]["automargin"])


class ThemeColours(unittest.TestCase):

    @staticmethod
    def contrast(first, second):
        """WCAG contrast ratio of two "#RRGGBB" colours."""

        def luminance(colour):
            channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [
                c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                for c in channels
            ]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        high, low = sorted([luminance(first), luminance(second)], reverse=True)
        return (high + 0.05) / (low + 0.05)

    def test_chart_colours_are_readable_in_both_themes(self):
        # Fixed colours replaced the placeholders in v1.0 (see theme.py): a
        # theme switch could leave placeholder-based charts in old colours.
        with open(PROJECT_ROOT / ".streamlit" / "config.toml", "rb") as file:
            config = tomllib.load(file)["theme"]

        surfaces = [
            config[mode][key]
            for mode in ["light", "dark"]
            for key in ["backgroundColor", "secondaryBackgroundColor"]
        ]

        for colour in theme.PALETTE:
            for surface in surfaces:
                with self.subTest(colour=colour, surface=surface):
                    self.assertGreaterEqual(
                        self.contrast(colour, surface), 3.0
                    )

    def test_no_chart_uses_theme_placeholder_colours(self):
        dashboard = PROJECT_ROOT / "dashboard"

        for path in [*dashboard.glob("components/*.py"),
                     *dashboard.glob("views/*.py")]:
            with self.subTest(path.name):
                self.assertNotRegex(
                    path.read_text(encoding="utf-8"), r'"#0000(0[1-9]|10)"'
                )

    def test_every_segment_has_its_own_colour(self):
        segments = data_service.load_segments()["Segment"]

        self.assertEqual(set(segments), set(theme.SEGMENT_COLORS))
        self.assertEqual(len(set(theme.SEGMENT_COLORS.values())), 4)


if __name__ == "__main__":
    unittest.main()
