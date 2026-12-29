"""Keyword vectors: a passage and a question must be cut into the same tokens (PR 2.6.2)."""

import pytest

from app.retrieval.sparse import (
    DIMENSIONS,
    idf,
    passage_weights,
    query_terms,
    sparsevec,
    tokenize,
)


# However a degree is written, it is one token, so "MTech" finds "M. Tech.".
@pytest.mark.parametrize(
    ("written", "token"),
    [
        ("M.Des.", "mdes"),
        ("M. Tech.", "mtech"),
        ("B Tech", "btech"),
        ("M-Tech", "mtech"),
        ("MTech", "mtech"),
        ("M.Sc.", "msc"),
        ("Ph.D.", "phd"),
        ("Ph. D", "phd"),
        ("M.B.A.", "mba"),
    ],
)
def test_a_degree_name_is_one_token(written, token) -> None:
    assert tokenize(written) == [token]


# Numbers keep their parts, and the commas of thousands disappear.
def test_numbers_stay_whole() -> None:
    assert tokenize("CGPA 8.5 in 2026-27, fee ₹1,00,000 on 10/11/2026") == [
        "cgpa", "8.5", "in", "2026-27", "fee", "100000", "on", "10/11/2026",
    ]  # fmt: skip


# A list of numbers is not one large number.
def test_a_list_of_numbers_is_not_joined() -> None:
    assert tokenize("Clauses 1,2,3") == ["clauses", "1", "2", "3"]


# Hindi words keep their vowel signs; the full stop (danda) is not part of a word.
def test_hindi_words_stay_whole() -> None:
    assert tokenize("छात्रावास शुल्क कितना है।") == ["छात्रावास", "शुल्क", "कितना", "है"]


# Devanagari digits are the same numbers.
def test_hindi_digits_are_numbers() -> None:
    assert tokenize("वर्ष २०२६") == ["वर्ष", "2026"]


# Hinglish is kept word for word, in any case.
def test_hinglish_is_cut_into_words() -> None:
    assert tokenize("Hostel FEE kab bharni hai?") == ["hostel", "fee", "kab", "bharni", "hai"]


# A word said twice weighs more than once, but not twice as much (BM25).
def test_a_repeated_word_weighs_more_but_less_than_double() -> None:
    weights = passage_weights("fee fee hostel")
    fee, hostel = query_terms("fee")[0], query_terms("hostel")[0]

    assert weights[hostel] < weights[fee] < 2 * weights[hostel]


# The same word in a longer passage weighs less.
def test_a_longer_passage_weighs_each_word_less() -> None:
    word = query_terms("fee")[0]

    short = passage_weights("fee")[word]
    long = passage_weights("fee " + "other " * 300)[word]

    assert long < short


# The same token always gets the same dimension, within the size of the column.
def test_a_token_has_one_fixed_dimension() -> None:
    first = query_terms("attendance")

    assert first == query_terms("Attendance attendance")
    assert 1 <= first[0] <= DIMENSIONS


# The text form pgvector reads.
def test_weights_are_written_as_a_sparse_vector() -> None:
    assert sparsevec({7: 0.5, 3: 1.25}) == "{3:1.25,7:0.5}/1000000000"
    assert sparsevec({}) == "{}/1000000000"


# A rare word says more than a common one, and no word counts against a passage.
def test_rare_words_weigh_more() -> None:
    assert idf(1000, 1) > idf(1000, 500) > idf(1000, 1000) > 0


def test_a_dash_between_numbers_is_the_same_however_it_is_written() -> None:
    assert tokenize("2024\u201325") == tokenize("2024\u201125") == ["2024-25"]


# Text taken from a PDF often repeats a Hindi vowel sign or the dot above.
def test_a_doubled_hindi_sign_is_read_once() -> None:
    assert tokenize("जोोधपुर संंस्थान") == tokenize("जोधपुर संस्थान")


@pytest.mark.parametrize(
    "question",
    ["what is the hostel fee for me", "hostel ka fee kitna hai", "hostel में fee कितना है"],
)
def test_the_small_words_of_a_question_are_not_searched(question) -> None:
    assert query_terms(question) == query_terms("hostel fee")


def test_words_that_look_small_but_matter_are_searched() -> None:
    assert len(query_terms("no dues IT May")) == 4
