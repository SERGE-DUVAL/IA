from assistant.config import MEMORY_FILE
from assistant.engine import load_memory
from assistant.retrieval import Entry, LexicalIndex
from assistant.text import normalize

MEMORY = load_memory(MEMORY_FILE)
INDEX = LexicalIndex(MEMORY)


def best(query):
    return INDEX.search(query)[0]


def test_normalize_removes_accents_and_punctuation():
    assert normalize("  Ça va ?  ") == "ca va"
    assert normalize("Qu’est-ce que l'IA") == "qu est ce que l ia"


def test_memory_file_is_loaded():
    assert len(MEMORY) > 100
    assert all(entry.origin == "memory" for entry in MEMORY)


def test_exact_match_ignores_case_and_punctuation():
    match = best("Comment tu vas ?")
    assert match.exact and match.score == 1.0
    assert match.entry.question == "comment tu vas"


def test_reordered_words_still_match():
    # Le cas qui échouait dans la première version (correspondance mot pour mot).
    match = best("tu vas comment")
    assert match.entry.question == "comment tu vas"
    assert match.score >= 0.82


def test_typo_is_corrected():
    assert best("bonjours").entry.question == "bonjour"
    assert best("bonjours").score >= 0.82
    assert best("qu'est ce qu'un algorithem").entry.question == "qu'est-ce qu'un algorithme"


def test_unknown_topic_is_not_confused_with_a_lookalike():
    # « capitale du Togo » ne doit pas renvoyer la réponse sur la France.
    assert best("quelle est la capitale du Togo").score < 0.70
    assert best("explique moi la photosynthèse").score < 0.70


def test_empty_query_returns_nothing():
    assert INDEX.search("   ") == []
    assert LexicalIndex([]).search("bonjour") == []


def test_learned_entries_are_searchable():
    learned = LexicalIndex([Entry("c'est quand les partiels", "En janvier.", "learned")])
    match = learned.search("les partiels c'est quand")[0]
    assert match.entry.answer == "En janvier."
    assert match.score >= 0.82
