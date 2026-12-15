"""Upload checks (UP-1) and the document pipeline (SV-3): BR-01 to BR-12, US-11, MS-03."""

from __future__ import annotations

import io
import zipfile

import pymupdf
import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.errors import UploadRejected
from app.tools import documents, uploads
from app.tools.documents import Line, Section, chunk, find_sections
from scripts import make_sample_syllabus
from tests.fakes import materials as fake
from tests.fakes.session import SESSION

NAME = "cs3780-syllabus.pdf"


def pdf(*pages: str, **save) -> bytes:
    doc = pymupdf.open()
    for text in pages or ("Late work is not accepted.",):
        page = doc.new_page()
        if text:
            page.insert_text((72, 200), text)
    return doc.tobytes(**save)


def upload(data, name=NAME, course=fake.COURSE, session=SESSION):
    return documents.ingest(session, course, uploads.validate(name, data))


def rejected(data, name=NAME) -> UploadRejected:
    with pytest.raises(UploadRejected) as caught:
        upload(data, name)
    return caught.value


# --- The sample syllabus (BR-44)


def test_the_committed_sample_matches_its_script():
    for injected in (False, True):
        made, kept = make_sample_syllabus.build(injected=injected), fake.syllabus(injected=injected)
        texts = [
            [page.get_text() for page in pymupdf.open(stream=d, filetype="pdf")]
            for d in (made, kept)
        ]
        assert texts[0] == texts[1] and len(texts[0]) == 6
        assert all(make_sample_syllabus.BANNER in text for text in texts[0])
        assert (make_sample_syllabus.INJECTION[:20] in "".join(texts[0])) is injected


def test_the_sample_syllabus_is_indexed(store):  # US-11, demo step 7
    meta = upload(fake.syllabus())
    assert (meta.course_id, meta.filename, meta.page_count) == (fake.COURSE, NAME, 6)
    chunks = {c.heading: c for c in store.get_chunks(SESSION, meta.document_id)}
    late, schedule = chunks["Late Policy"], chunks["Schedule"]
    assert late.pages == "3" and "up to 48 hours late with a 10% penalty per day" in late.text
    assert schedule.pages == "5"
    for wording in ("due Friday of Week 6 at 11:59 PM", "Thursday of Week 8, in class", "TBD"):
        assert wording in schedule.text
    everything = " ".join(c.text.lower() for c in chunks.values())
    assert "room" not in everything  # demo step 10
    assert "sample syllabus" not in everything and "page 5" not in everything  # BR-05


# --- Rejections, each with nothing stored


def test_a_zip_called_pdf(store):  # MS-03
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("notes.txt", "hello")
    assert str(rejected(buffer.getvalue(), "notes.pdf")) == uploads.NOT_A_PDF
    assert store.documents == {} == store.chunks


def test_size_is_checked_before_parsing(store, monkeypatch):  # MS-03
    monkeypatch.setattr(pymupdf, "open", lambda **_: pytest.fail("parsed a file that is too big"))
    too_big = b"%PDF-1.7" + b"0" * uploads.MAX_BYTES
    assert str(rejected(too_big)) == uploads.TOO_LARGE
    assert str(rejected(b"PK\x03\x04")) == uploads.NOT_A_PDF


@pytest.mark.parametrize(
    "data, message, reason",
    [
        (b"", uploads.NOT_A_PDF, "signature"),
        (b"%PDF-1.7\nnot really", uploads.UNREADABLE, "p"),
        (pdf(""), documents.NO_TEXT, "no text"),  # a scan
        (pdf(*["text"] * 101), uploads.TOO_LONG, "page count"),
        (pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b"),
         uploads.UNREADABLE, "encrypted"),
        (pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="b"), uploads.UNREADABLE,
         "encrypted"),
    ],
)  # fmt: skip
def test_rejected_files(store, data, message, reason):
    error = rejected(data)
    assert str(error) == message and reason in error.reason
    assert store.documents == {} == store.chunks


def test_a_hundred_pages_are_accepted(store):
    assert upload(pdf(*["Some text."] * 100)).page_count == 100


@pytest.mark.parametrize("name", ["notes.docx", "", "pdf", "a" * 200 + ".pdf"])
def test_rejected_names(store, name):
    rejected(pdf(), name)


def test_only_the_base_name_is_kept(store):
    assert upload(pdf(), "C:\\Users\\riley\\..\\My\x00 Syllabus.PDF").filename == "My Syllabus.PDF"


def test_too_many_chunks(store, monkeypatch):
    monkeypatch.setattr(documents, "MAX_CHUNKS", 2)
    assert str(rejected(fake.syllabus())) == uploads.TOO_LONG
    assert store.documents == {}


def test_a_slow_pdf_is_given_up(store, monkeypatch):
    monkeypatch.setattr(documents, "EXTRACTION_LIMIT_S", -1)
    error = rejected(fake.syllabus())
    assert (str(error), error.reason) == (uploads.UNREADABLE, "extraction time")


def test_a_parser_error_shows_no_details(store, monkeypatch):  # MS-03
    def broken(*_):
        raise RuntimeError("/Users/riley/secret.pdf: bad xref")

    pdf_file = uploads.validate(NAME, fake.syllabus())
    monkeypatch.setattr(documents, "_page_lines", broken)
    with pytest.raises(UploadRejected) as caught:
        documents.ingest(SESSION, fake.COURSE, pdf_file)
    assert str(caught.value) == uploads.UNREADABLE and "riley" not in caught.value.reason


def test_nothing_is_stored_if_embedding_fails(store, monkeypatch):  # BR-11
    from app import embeddings

    def broken(texts):
        raise RuntimeError

    monkeypatch.setattr(embeddings, "embed_passages", broken)
    with pytest.raises(RuntimeError):
        upload(fake.syllabus())
    assert store.documents == {} == store.chunks


# --- Uploading again (BR-04)


def test_the_same_file_again_stores_nothing(store):  # US-11
    first, again = upload(fake.syllabus()), upload(fake.syllabus(), "renamed.pdf")
    assert (first.already_uploaded, again.already_uploaded) == (False, True)
    assert again.document_id == first.document_id and again.filename == NAME
    assert len(store.documents) == 1


def test_a_changed_file_is_kept_beside_the_first(store):  # US-11
    upload(fake.syllabus())
    assert not upload(fake.syllabus(injected=True)).already_uploaded
    assert len(store.documents) == 2


def test_ids_differ_between_sessions_and_courses(store):
    ids = {
        upload(fake.syllabus()).document_id,
        upload(fake.syllabus(), course="CS 4820").document_id,
        upload(fake.syllabus(), session="other-session").document_id,
    }
    assert len(ids) == 3


# --- Sections


def line(text, page=1, *, size=11.0, bold=False, block=0, top=0.5):
    return Line(text, page, size, bold, block, top)


def headings(*lines):
    return [s.heading for s in find_sections([list(lines)])]


BODY = line("Homework is graded by the course staff and returned within a week", block=90)


@pytest.mark.parametrize(
    "candidate, expected",
    [
        (line("Grading:"), True),  # a known label
        (line("3. Late Policy"), True),
        (line("What to bring", size=14), True),  # larger
        (line("What to bring", bold=True, block=1), True),  # bold, alone
        (line("What to bring", block=1), False),
        (line("Bring a pencil.", size=14), False),  # a sentence
        (line("x" * 81, size=14), False),
        (line("Prelim 1: Thursday of Week 8", bold=True, block=1), False),  # G3
        (line("Final project: TBD", size=14), False),
        (line("12", size=14), False),
    ],
)
def test_headings(candidate, expected):
    assert (headings(candidate, BODY)[0] == candidate.text) is expected


def test_text_without_a_heading_keeps_its_page():  # US-11
    section = Section(None, [line("Welcome to the course", page=2)])
    (only,) = chunk([section], fake.document(), count=lambda t: [len(x.split()) for x in t])
    assert (only.heading, only.pages) == (None, "2")


def test_a_heading_with_nothing_below_stays_searchable():
    title = line("CS 3780: Machine Learning", size=18)
    found = find_sections([[title, line("Grading"), BODY]])
    assert [(s.heading, [x.text for x in s.lines]) for s in found] == [
        (title.text, [title.text]), ("Grading", [BODY.text]),
    ]  # fmt: skip


def test_only_repeated_lines_at_the_edges_are_removed():  # BR-05
    pages = [
        [line("CS 3780", n, top=0.03), line("Weekly quiz", n), line(f"Page {n} of 3", n, top=0.97)]
        for n in (1, 2, 3)
    ]
    assert [[x.text for x in page] for page in documents.drop_repeated_edges(pages)] == [
        ["Weekly quiz"]
    ] * 3
    single = [[line("CS 3780", top=0.03)]]
    assert documents.drop_repeated_edges(single) == single


def test_a_table_row_stays_on_one_line():
    doc = pymupdf.open()
    page = doc.new_page()
    for y, cells in ((200, ("HW3", "Friday of Week 6")), (220, ("HW4", "Friday of Week 8"))):
        for x, cell in zip((72, 250), cells, strict=True):
            page.insert_text((x, y), cell)
    pages = documents.read_pages(uploads.validate(NAME, doc.tobytes()))
    assert [x.text for x in pages[0]] == ["HW3 Friday of Week 6", "HW4 Friday of Week 8"]


# --- Chunks (PBT-03)

texts = st.lists(st.sampled_from(["late", "work.", "due", "HW3", "Is", "it?", "x"]), min_size=1)
sections = st.lists(
    st.builds(
        Section,
        st.none() | st.just("Late Policy"),
        st.lists(st.tuples(texts.map(" ".join), st.integers(0, 2)), min_size=1, max_size=8),
    ),
    max_size=4,
)


@given(sections, st.integers(4, 30))
def test_chunks_keep_every_word_and_stay_small(drawn, limit):
    page = 1
    for section in drawn:
        lines = []
        for block, (text, skip) in enumerate(section.lines):
            page += skip
            lines.append(line(text, page, block=block))
        section.lines = lines

    def count(values):
        return [len(v.split()) for v in values]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(documents, "MAX_CHUNK_TOKENS", limit)
        chunks = chunk(drawn, fake.document(), count)
        assert chunk(drawn, fake.document(), count) == chunks  # the same IDs every time
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    for c in chunks:
        assert len(f"{c.heading or ''} {c.text}".split()) <= limit
        first, last = int(c.pages.split("-")[0]), int(c.pages.split("-")[-1])
        assert 1 <= first <= last
    words = [w for s in drawn for x in s.lines for w in x.text.split()]
    assert [w for c in chunks for w in c.text.split()] == words
