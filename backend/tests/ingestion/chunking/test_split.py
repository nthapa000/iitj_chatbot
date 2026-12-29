"""Tests for cutting a long section into pieces of about 300 tokens."""

from ingestion.chunking.split import estimate_tokens, split_units


# A sentence of about `tokens` tokens.
def sentence(tag: str, tokens: int = 100) -> str:
    return f"{tag} " + "word " * int(tokens * 4 / 5) + "end."


def test_hindi_needs_more_tokens_for_each_letter():
    assert estimate_tokens("abcdefgh") == 2
    assert estimate_tokens("शुल्कभुग") == 4


def test_a_short_section_stays_whole():
    units = [sentence("a"), sentence("b"), sentence("c"), sentence("d")]
    assert split_units(units) == [units]


def test_a_long_section_is_cut_between_blocks_near_the_target():
    units = [sentence(str(number)) for number in range(9)]
    pieces = split_units(units)
    assert [unit for piece in pieces for unit in piece] == units
    assert all(estimate_tokens(" ".join(piece)) <= 450 for piece in pieces)
    assert len(pieces) == 3


# "Is absent for eight weeks" means nothing without the line that says what happens then.
def test_a_cut_inside_a_list_repeats_the_line_that_introduces_it():
    intro = "A student may be terminated if the student:"
    items = [sentence(f"({letter}) is absent", 120) for letter in "abcdef"]
    pieces = split_units([intro, *items])
    assert len(pieces) > 1
    assert all(piece[0] == intro for piece in pieces)
    assert [unit for piece in pieces for unit in piece if unit != intro] == items


def test_a_small_rest_joins_the_piece_before_it():
    units = [sentence("a", 200), sentence("b", 200), sentence("c", 200), "Short rest."]
    pieces = split_units(units)
    assert pieces[-1][-1] == "Short rest."
    assert estimate_tokens(" ".join(pieces[-1])) > 80


def test_one_very_long_paragraph_is_cut_between_sentences_with_one_overlap():
    sentences = [sentence(str(number), 90) for number in range(10)]
    pieces = split_units([" ".join(sentences)])
    assert all(estimate_tokens(" ".join(piece)) <= 450 for piece in pieces)
    assert pieces[1][0] == pieces[0][-1]


# Two Devanagari characters make a token, and a text may have no space at all.
def test_very_long_hindi_text_and_text_without_spaces_are_cut_to_size():
    for text in ("अनुसूची " * 700, "x" * 6000):
        pieces = split_units([text])
        assert max(estimate_tokens(" ".join(piece)) for piece in pieces) <= 550


def test_an_alternative_without_a_marker_keeps_the_line_that_introduces_it():
    intro = "Candidates must have one of the following qualifications"
    units = [intro, "A degree " + "x " * 500, "Or", "A diploma " + "y " * 600]
    assert all(intro in piece for piece in split_units(units))


def test_a_sentence_broken_over_two_lines_is_not_cut():
    units = [
        "word " * 230,
        "refunded if the request is received by the date",
        "given in the offer.",
    ]
    units.append("Another paragraph. " + "z " * 600)
    pieces = split_units(units)
    assert any(units[1] in piece and units[2] in piece for piece in pieces)
