"""Render profile schema compliance tests."""
import json
import os
import unittest


class TestRenderProfileSchema(unittest.TestCase):
    """Test that render profile JSON conforms to the expected schema."""

    @classmethod
    def setUpClass(cls):
        """Load the example render profile JSON file."""
        profile_path = os.path.join(
            os.path.dirname(__file__), "..", "data", "render-profiles", "example-flat-sticker.json"
        )
        with open(profile_path, "r") as f:
            cls.profile = json.load(f)

    def test_required_fields_present(self):
        """Verify all required fields exist in the render profile."""
        required_fields = ["style", "setting", "negative_prompt", "width", "height", "cfg"]
        for field in required_fields:
            self.assertIn(field, self.profile, f"Required field '{field}' missing")

    def test_optional_fields_present(self):
        """Verify optional fields exist in the render profile."""
        optional_fields = ["steps", "sampler", "model", "licence_note"]
        for field in optional_fields:
            self.assertIn(field, self.profile, f"Optional field '{field}' missing")

    def test_field_types(self):
        """Verify field types match the schema specification."""
        # Integer fields
        int_fields = ["width", "height", "cfg", "steps"]
        for field in int_fields:
            self.assertIsInstance(
                self.profile[field], int,
                f"Field '{field}' should be int, got {type(self.profile[field]).__name__}"
            )

        # String fields
        str_fields = ["style", "setting", "negative_prompt", "model", "licence_note"]
        for field in str_fields:
            self.assertIsInstance(
                self.profile[field], str,
                f"Field '{field}' should be str, got {type(self.profile[field]).__name__}"
            )

    def test_exact_values(self):
        """Verify exact values match the contract specification."""
        self.assertEqual(self.profile["style"], "none")
        self.assertEqual(self.profile["width"], 896)
        self.assertEqual(self.profile["height"], 1152)
        self.assertEqual(self.profile["cfg"], 1)
        self.assertEqual(self.profile["steps"], 8)


if __name__ == "__main__":
    unittest.main()
