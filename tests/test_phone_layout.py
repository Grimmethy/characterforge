import re
import unittest
from pathlib import Path

CSS_PATH = Path(__file__).resolve().parent.parent / "web" / "style.css"
MEDIA_HEAD = "@media (max-width:700px)"


def _read_css():
    return CSS_PATH.read_text(encoding="utf-8")


def _split_phone_block(css):
    """Return (block_body, text_outside_block) for the @media (max-width:700px) block."""
    start = css.find(MEDIA_HEAD)
    if start < 0:
        raise AssertionError("no @media (max-width:700px) block found in web/style.css")
    open_brace = css.index("{", start)
    depth = 0
    end = None
    for i in range(open_brace, len(css)):
        ch = css[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end is None:
        raise AssertionError("unterminated @media (max-width:700px) block")
    block = css[open_brace + 1:end]
    outside = css[:start] + css[end + 1:]
    return block, outside


def _rule_body(block, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", block)
    return m.group(1) if m else None


class PhoneLayoutTest(unittest.TestCase):
    def setUp(self):
        self.css = _read_css()
        self.block, self.outside = _split_phone_block(self.css)

    def test_phone_block_stacks_body_as_column(self):
        body = _rule_body(self.block, "body")
        self.assertIsNotNone(body, "no body rule inside the 700px block")
        self.assertIn("flex-direction:column", body)

    def test_phone_block_side_is_full_width_and_capped_height(self):
        side = _rule_body(self.block, "#side")
        self.assertIsNotNone(side, "no #side rule inside the 700px block")
        self.assertIn("width:100%", side)
        self.assertIn("max-height:40%", side)
        self.assertIn("overflow:auto", side)

    def test_phone_block_main_fills_remaining_height(self):
        main = _rule_body(self.block, "#main")
        self.assertIsNotNone(main, "no #main rule inside the 700px block")
        self.assertIn("flex:1", main)
        self.assertIn("overflow:auto", main)

    def test_desktop_rules_unchanged_outside_block(self):
        self.assertIn("body{margin:0;display:flex;height:100vh", self.outside)
        self.assertIn("#side{width:250px;", self.outside)
        self.assertIn("#side{width:290px}", self.outside)


if __name__ == "__main__":
    unittest.main()
