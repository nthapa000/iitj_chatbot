"""Tests for cutting one document into chunks with headers, links and stable ids."""

from datetime import date
from uuid import uuid4

from app.corpus.public import ChunkSource
from ingestion.chunking.chunker import chunk_document
from ingestion.parser.tree import Block, DocumentTree

WORDS = "Students must attend every class of the course they registered for in this term. "


def source(**fields) -> ChunkSource:
    given = {
        "version_id": str(uuid4()),
        "title": "PG Regulations",
        "doc_type": "regulation",
        "published": None,
        "applies_to": None,
        "source_url": "https://iitj.ac.in/a.pdf",
        "parsed_uri": "parsed/a",
    }
    return ChunkSource(**(given | fields))


def tree(blocks: list[Block], method: str = "mineru") -> DocumentTree:
    return DocumentTree(blocks=blocks, method=method, quality=1.0)


def heading(text: str, level: int = 1) -> Block:
    return Block(type="heading", text=text, level=level)


def para(text: str, page: int = 1) -> Block:
    return Block(type="para", text=text, page=page)


def clauses() -> list[Block]:
    blocks = [heading("6 Evaluation")]
    for number in ("6.2 Grades", "6.3 Attendance", "6.4 Summer term"):
        blocks += [heading(number), para(WORDS * 10)]
    return blocks


def test_every_clause_is_its_own_chunk_and_starts_with_its_heading():
    chunks = chunk_document(source(), tree(clauses()))
    assert [chunk.section_path[-1] for chunk in chunks] == [
        "6.2 Grades",
        "6.3 Attendance",
        "6.4 Summer term",
    ]
    assert chunks[1].text.startswith("6.3 Attendance\n")
    assert {chunk.kind for chunk in chunks} == {"clause"}


def test_the_header_says_what_it_is_for_whom_and_which_part():
    who = {"programs": ["MTech", "PhD"], "mode": ["regular"], "enrolled_from": 202207}
    found = chunk_document(source(applies_to=who, published=date(2022, 8, 1)), tree(clauses()))
    assert found[1].context_header == (
        "PG Regulations. For MTech and PhD students, regular mode, who joined from July 2022. "
        "Published August 2022. Section 6 Evaluation > 6.3 Attendance."
    )


def test_neighbours_and_the_bigger_passage_are_linked():
    first, second, third = chunk_document(source(), tree(clauses()))
    assert (first.prev_id, first.next_id, second.prev_id) == (None, second.chunk_id, first.chunk_id)
    assert third.next_id is None
    assert {first.parent_id, second.parent_id, third.parent_id} == {first.chunk_id}


def test_the_same_version_gives_the_same_ids_and_another_version_other_ids():
    one = source()
    ids = [chunk.chunk_id for chunk in chunk_document(one, tree(clauses()))]
    assert [chunk.chunk_id for chunk in chunk_document(one, tree(clauses()))] == ids
    assert ids[0] != chunk_document(source(), tree(clauses()))[0].chunk_id


def test_a_short_web_page_is_one_chunk():
    page = tree([heading("Office of Academics"), para(WORDS), para("Room 101")], "html")
    [chunk] = chunk_document(source(doc_type="office_page"), page)
    assert (chunk.kind, chunk.parent_id) == ("page", None)
    assert chunk.text == f"Office of Academics\n{WORDS.strip()}\nRoom 101"


def test_a_short_notice_file_is_one_notice_chunk():
    [chunk] = chunk_document(source(doc_type="notice"), tree([para("The office is closed.")]))
    assert chunk.kind == "notice"


def test_a_fee_row_can_be_read_alone_and_points_to_its_table():
    rows = [["Particulars", "Amount (Rs.)"], ["Admission Fee (One Time)", "3,800"]]
    fees = Block(type="table", rows=rows, header_rows=1, page=2)
    blocks = [heading("Fees"), para(WORDS * 30), fees]
    table, row = chunk_document(source(doc_type="fee"), tree(blocks))[-2:]
    assert (table.kind, row.kind) == ("table", "table_row")
    assert row.text == "Particulars: Admission Fee (One Time); Amount (Rs.): 3,800"
    assert (row.parent_id, row.page, row.prev_id) == (table.chunk_id, 2, None)


def test_a_fee_row_of_a_short_page_points_to_the_page():
    rows = [["Particulars", "Amount (Rs.)"], ["Admission Fee", "3,800"]]
    fees = Block(type="table", rows=rows, header_rows=1)
    page, row = chunk_document(source(doc_type="fee"), tree([fees], "html"))
    assert (page.kind, row.kind, row.parent_id) == ("page", "table_row", page.chunk_id)


def test_a_faq_page_is_cut_between_questions():
    blocks = [heading("FAQ")]
    for number in range(8):
        blocks += [heading(f"How is case {number} handled?", 3), para(WORDS * 5)]
    chunks = chunk_document(source(doc_type="office_page"), tree(blocks, "html"))
    assert len(chunks) > 1
    assert {chunk.kind for chunk in chunks} == {"faq"}
    for chunk in chunks:
        assert chunk.text.count("How is case") == chunk.text.count("handled?")
        assert chunk.text.rstrip().endswith("term.")


def test_two_courses_never_share_a_chunk():
    blocks = []
    for name in ("Signals", "Circuits"):
        blocks += [
            Block(type="table", rows=[["Title", name], ["L-T-P", "3-0-0"]]),
            heading("Objective"),
            para(f"Learn {name.lower()}."),
        ]
    chunks = chunk_document(source(doc_type="program"), tree(blocks * 1 + [para(WORDS * 30)]))
    assert [chunk.section_path[0] for chunk in chunks[:2]] == ["Signals", "Circuits"]
    assert "circuits" not in chunks[0].text


def test_no_chunk_is_far_above_the_limit():
    chunks = chunk_document(source(), tree([para(WORDS * 200)]))
    assert len(chunks) > 5
    assert max(chunk.tokens for chunk in chunks) <= 450


def test_a_few_questions_in_a_long_report_do_not_make_it_a_question_page():
    blocks = [para(WORDS * 3) for _ in range(40)]
    blocks += [para(f"Why does item {number} matter?") for number in range(5)]
    chunks = chunk_document(source(doc_type="institutional_data"), tree(blocks))
    assert "faq" not in {chunk.kind for chunk in chunks}


def test_the_short_line_above_a_table_stays_with_the_table():
    rows = [["Code", "Course"], ["CSL1010", "Programming"]]
    listed = Block(type="table", rows=rows, header_rows=1)
    blocks = [heading("Electives"), para(WORDS * 30), heading("Core"), para("Courses:"), listed]
    table = chunk_document(source(), tree(blocks))[-1]
    assert table.text == "Core\nCourses:\nCode | Course\nCSL1010 | Programming"


# The programme pages keep their questions in a table that only serves the layout.
def test_questions_in_a_layout_table_are_cut_between_questions():
    rows = [["Hostels", ""]]
    for number in range(8):
        rows += [[f"(Q{number})", f"How is room {number} given?"], ["", WORDS * 5]]
    page = tree([heading("FAQs"), Block(type="table", rows=rows)], "html")
    chunks = chunk_document(source(doc_type="faq"), page)
    assert len(chunks) > 1
    assert {chunk.kind for chunk in chunks} == {"faq"}
    for chunk in chunks:  # each answer of the test says "term." five times
        assert chunk.text.count("term.") == 5 * chunk.text.count("How is room")


def test_every_piece_of_a_long_answer_starts_with_its_question():
    blocks = [heading("FAQ")]
    for number in range(4):
        blocks += [
            heading(f"How is case {number} handled?", 3),
            para(WORDS * (40 if number else 5)),
        ]
    chunks = chunk_document(source(doc_type="faq"), tree(blocks, "html"))
    long_pieces = [chunk for chunk in chunks if "case 0" not in chunk.text]
    assert len(long_pieces) > 3
    assert all(chunk.text.startswith("How is case") for chunk in long_pieces)
    assert max(chunk.tokens for chunk in chunks) <= 500


def test_the_heading_of_an_empty_section_is_in_the_text():
    blocks = clauses() + [heading("9 Compulsory courses in the first semester")]
    text = "\n".join(chunk.text for chunk in chunk_document(source(), tree(blocks)))
    assert "6 Evaluation" in text and "9 Compulsory courses in the first semester" in text


def test_a_long_question_and_answer_in_one_line_still_names_the_question_in_every_piece():
    blocks = [heading("FAQ")]
    for number in range(4):
        blocks.append(para(f"Q{number}. Who can apply {number}? " + WORDS * 30))
    chunks = chunk_document(source(doc_type="faq"), tree(blocks, "html"))
    answers = [chunk for chunk in chunks if "term." in chunk.text]
    assert len(answers) > 4
    assert all("Who can apply" in chunk.text for chunk in answers)


def test_the_header_does_not_name_a_programme_called_other():
    who = {"programs": ["PGD", "MBA", "Other"], "mode": ["executive"]}
    [chunk] = chunk_document(source(applies_to=who), tree([para("The calendar.")]))
    assert "For PGD and MBA students, executive mode." in chunk.context_header
    who = {"programs": ["Other"], "enrolled_from": 202307}
    [chunk] = chunk_document(source(applies_to=who), tree([para("x.")]))
    assert "For students of other programmes, who joined from July 2023." in chunk.context_header


def test_the_name_of_a_table_moves_to_the_table():
    rows = [["Code", "Course"], ["CSL1010", "Programming"]]
    listed = Block(type="table", rows=rows, header_rows=1)
    blocks = [para(WORDS * 30), para("Table 7. Semester plan"), listed]
    table = chunk_document(source(), tree(blocks))[-1]
    assert table.text.startswith("Table 7. Semester plan\n")
