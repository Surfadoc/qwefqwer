from medivoice.settings import Settings
from medivoice.vocabulary import Vocabulary


def test_hotwords_contain_seed_terms():
    v = Vocabulary(Settings())
    hot = set(v.hotwords())
    # A few high-signal medical terms must survive.
    assert any(t in hot for t in ["bradycardia", "tachycardia", "dyspnea"])


def test_custom_vocab_merged():
    s = Settings(custom_vocabulary=["Apixaban", "Empagliflozin"])
    v = Vocabulary(s)
    assert "Empagliflozin" in v.hotwords()


def test_correct_preserves_unrelated_words():
    v = Vocabulary(Settings())
    out = v.correct("The patient went home.")
    assert out == "The patient went home."


def test_correct_pulls_close_misspelling():
    v = Vocabulary(Settings(custom_vocabulary=["empagliflozin"]))
    # "empagliflozen" -> "empagliflozin" (one-letter substitution, high score)
    out = v.correct("Started empagliflozen this morning.")
    assert "empagliflozin" in out.lower()
