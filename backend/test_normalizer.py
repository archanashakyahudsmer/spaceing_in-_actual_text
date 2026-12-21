import unittest
from pypdf.generic import ByteStringObject, TextStringObject
from backend.normalizer import decode_pdf_actual_text, normalize_span_boundaries


class ActualTextNormalizationTests(unittest.TestCase):
    def test_boundary_whitespace_only(self):
        self.assertEqual(normalize_span_boundaries("  Hello   World  "), " Hello   World ")

    def test_internal_spacing_is_preserved(self):
        self.assertEqual(normalize_span_boundaries("Hello    World"), " Hello    World ")

    def test_empty_text_is_unchanged(self):
        self.assertEqual(normalize_span_boundaries(""), "")
        self.assertEqual(normalize_span_boundaries("   "), "   ")

    def test_malformed_byte_string_terminal_nul_is_decoded(self):
        raw = ByteStringObject(b" is \x00")
        self.assertEqual(decode_pdf_actual_text(raw), " is ")

    def test_normal_pdf_text_string_keeps_text(self):
        self.assertEqual(decode_pdf_actual_text(TextStringObject(" Hello ")), " Hello ")


if __name__ == "__main__":
    unittest.main()
