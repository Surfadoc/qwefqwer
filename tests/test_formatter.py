from medivoice.formatter import format_transcript


def test_unit_normalization():
    s = format_transcript("Blood pressure 120 over 80 millimeters of mercury.")
    assert "mmHg" in s


def test_milligrams_per_deciliter():
    s = format_transcript("Glucose 95 milligrams per deciliter.")
    assert "mg/dL" in s


def test_capitalization():
    s = format_transcript("the patient is alert. she denies chest pain.")
    assert s.startswith("The patient")
    assert "She denies" in s


def test_smart_punctuation_strip_space_before_period():
    s = format_transcript("hello world .")
    assert "world." in s
