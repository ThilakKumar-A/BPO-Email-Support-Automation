from app.rag import decode_knowledge_file, split_text_by_period


def test_decode_knowledge_file_utf8():
    assert decode_knowledge_file("Refund within 30 days.".encode("utf-8")) == "Refund within 30 days."


def test_decode_knowledge_file_utf8_bom():
    assert decode_knowledge_file("Policy text.".encode("utf-8-sig")) == "Policy text."


def test_split_text_by_period_creates_overlapping_chunks():
    text = "One. Two. Three. Four. Five. Six. Seven. Eight. Nine."
    chunks = split_text_by_period(text, chunk_sentences=3, overlap_sentences=1)
    assert len(chunks) >= 2
    assert chunks[0].startswith("One.")
    assert all(chunk.endswith(".") or chunk[-1].isdigit() for chunk in chunks)


def test_split_text_by_period_single_sentence():
    assert split_text_by_period("Only one sentence.", chunk_sentences=8, overlap_sentences=1) == [
        "Only one sentence."
    ]


def test_split_text_by_period_empty_text():
    assert split_text_by_period("   ", chunk_sentences=8, overlap_sentences=1) == []
