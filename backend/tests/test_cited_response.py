import json
from datetime import date

from backend.generation.formatter import NO_EVIDENCE_ANSWER, format_response
from backend.generation.prompt import build_prompt
from backend.retrieval.scope import RetrievalScope


def test_answer_links_quotes_to_context_passages_and_omits_unresolved_paragraphs():
    passages = [{
        "id": "context-only",
        "title": "Cross-referenced source",
        "source_file": "related.pdf",
        "context_header": "Relevant section",
        "source_type": "statute",
        "document": "A verbatim\nexcerpt from the supplied passage. A second supporting sentence.",
        "start_page": 2,
    }]
    search_results = [{"id": "excluded", "metadata": {"title": "Other result"}}]
    draft = json.dumps({
        "complete": True,
        "paragraphs": [
            {
                "text": "Passage-based answer.",
                "citations": [{"passage": 1, "excerpt": 1}, {"passage": 1, "excerpt": 2}],
            },
            {
                "text": "Unresolved paragraph.",
                "citations": [{"passage": 2, "excerpt": 1}],
            },
        ],
    })

    result = format_response(draft, search_results, {}, "Question", passages)

    assert result["evidence_status"] == "partial"
    assert result["answer"] == "Passage-based answer."
    assert result["answer_paragraphs"][0]["citations"] == [
        {"chunk_id": "context-only", "quote": passages[0]["document"]},
    ]
    assert [source["chunk_id"] for source in result["sources"]] == ["context-only"]
    assert result["sources"][0]["start_page"] == 2
    prompt = build_prompt("Question", passages, (RetrievalScope("us-wi", date(2026, 12, 7)),))
    assert '"id": 1' in prompt and "A verbatim" in prompt and "Other result" not in prompt


def test_out_of_range_excerpt_produces_an_insufficient_evidence_answer():
    draft = json.dumps({
        "complete": True,
        "paragraphs": [{
            "text": "Unsupported answer.",
            "citations": [{"passage": 1, "excerpt": 2}],
        }],
    })

    result = format_response(draft, [], {}, "Question", [
        {"id": "source", "document": "The real source text."},
    ])

    assert result["answer"] == NO_EVIDENCE_ANSWER
    assert result["answer_paragraphs"] == []
    assert result["sources"] == []
    assert result["evidence_status"] == "insufficient"
    assert result["flags"]["LOW_CONFIDENCE"]


def test_paragraph_may_cite_one_excerpt_per_listed_rule():
    passages = [{"id": "s", "document": "Rule one applies. Rule two applies. Rule three applies. Rule four applies. Rule five applies."}]
    draft = json.dumps({
        "complete": True,
        "paragraphs": [{
            "text": "Five rules apply.",
            "citations": [{"passage": 1, "excerpt": n} for n in (1, 2, 3, 4, 5)],
        }],
    })

    result = format_response(draft, [], {}, "Question", passages)

    assert result["evidence_status"] == "supported"
    assert result["answer_paragraphs"][0]["citations"] == [{"chunk_id": "s", "quote": passages[0]["document"]}]
