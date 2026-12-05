import io

import numpy as np
import pytest
from sqlalchemy import text

from app.core.exceptions import ExternalServiceError
from app.integrations.llm.embeddings import EMBEDDING_DIM, QUERY_PREFIX, document_prompt, normalise
from app.integrations.llm.factory import set_overrides
from app.modules.knowledge import processing
from app.modules.knowledge.processing import chunk_pages, extract_pages, looks_like_medical_advice
from tests.fakes import FakeEmbedder, RuleLLM, ScriptedLLM
from tests.helpers import make_staff, owner_setup

A = "/api/v1"

RETURNS_SOP = """# Expired Stock Returns Procedure

Expired medicines must be quarantined in the red expiry bin immediately. Never sell expired stock.

Supplier returns: contact the supplier representative within seven days, prepare a return note listing every batch
number, and attach the signed quarantine form. Credit notes are issued by the supplier after inspection.
"""
COLD_SOP = """# Cold Chain Storage

Refrigerated products such as insulin vials must be stored between two and eight degrees Celsius. Record the
refrigerator temperature twice daily in the temperature log and report any excursion to the branch manager.
"""
PAYMENT_SOP = """# Supplier Payment Policy

Invoices are paid within thirty days of goods receipt. Payments above fifty thousand taka require owner approval.
"""


async def upload(client, headers, name, content, ctype="text/plain", expect=201, title=None):
    data = {"title": title} if title else None
    r = await client.post(f"{A}/knowledge/documents", headers=headers, data=data,
                          files={"file": (name, content if isinstance(content, bytes) else content.encode(), ctype)})
    assert r.status_code == expect, r.text
    return r.json()


@pytest.fixture
def ai():
    emb, llm = FakeEmbedder(), RuleLLM()
    set_overrides(llm=llm, embedder=emb)
    return emb, llm


# ----------------------------------------------------------------------------- pure processing
def test_chunker_keeps_paragraphs_overlaps_and_bounds_size():
    paras = [f"Paragraph {i}. " + "word " * 60 for i in range(8)]
    chunks = chunk_pages([(None, "\n\n".join(paras))], target=500, overlap=80)
    assert len(chunks) > 3 and [c.index for c in chunks] == list(range(len(chunks)))
    assert all(len(c.text) <= 500 + 80 + 20 for c in chunks)
    assert chunks[1].text[:40].strip() in chunks[0].text  # overlap carries context forward


def test_chunker_splits_giant_paragraphs_and_ignores_empty_pages():
    giant = ("Sentence number one is here. " * 200).strip()
    chunks = chunk_pages([(1, ""), (2, giant)], target=400)
    assert len(chunks) >= 10 and all(c.page == 2 for c in chunks) and all(len(c.text) <= 520 for c in chunks)
    assert chunk_pages([(None, "   \n\n  ")]) == []


def test_extracts_txt_docx_and_pdf():
    assert extract_pages("héllo wörld".encode(), ".txt")[0][1] == "héllo wörld"
    from docx import Document

    d = Document()
    d.add_paragraph("Quarantine expired stock.")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Fridge", "2-8C"
    buf = io.BytesIO()
    d.save(buf)
    text_ = extract_pages(buf.getvalue(), ".docx")[0][1]
    assert "Quarantine expired stock." in text_ and "Fridge | 2-8C" in text_
    pdf = _tiny_pdf("Supplier return window is seven days")
    assert "Supplier return window is seven days" in extract_pages(pdf, ".pdf")[0][1]
    with pytest.raises(Exception):
        extract_pages(b"not a pdf", ".pdf")


def _tiny_pdf(msg: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({msg}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()


def test_medical_advice_guard_flags_clinical_questions_only():
    for q in ["What dosage of paracetamol should I give my child?", "Can I take ibuprofen with warfarin?",
              "How many mg of amoxicillin for an infection?", "Is it safe to take aspirin while pregnant?",
              "What medicine for headache?", "Please prescribe something for my fever"]:
        assert looks_like_medical_advice(q), q
    for q in ["What is our procedure for returning expired stock?", "How do we store insulin in the fridge?",
              "Show all items by dosage form", "Which supplier policy covers late payments?"]:
        assert not looks_like_medical_advice(q), q


def test_embedding_helpers():
    v = normalise(np.ones(EMBEDDING_DIM))
    assert abs(sum(x * x for x in v) - 1) < 1e-5
    assert len(normalise(np.ones((7, EMBEDDING_DIM)))) == EMBEDDING_DIM  # token-level output is mean-pooled
    with pytest.raises(ExternalServiceError):
        normalise(np.ones(256))
    assert document_prompt("x", None) == "title: none | text: x" and QUERY_PREFIX.startswith("task: search result")


# ----------------------------------------------------------------------------- ingestion
async def test_upload_extracts_chunks_embeds_and_stores_vectors(client, ai):
    emb, _ = ai
    h, _ = await owner_setup(client)
    doc = await upload(client, h, "returns.md", RETURNS_SOP, "text/markdown")
    assert doc["status"] == "ready" and doc["chunk_count"] >= 1 and doc["title"] == "returns" and emb.document_calls == 1
    from app.db.session import get_engine

    async with get_engine().connect() as conn:
        row = (await conn.execute(text(
            "SELECT count(*), min(vector_dims(embedding)), count(DISTINCT organization_id) FROM knowledge_chunks"))).one()
    assert row[0] == doc["chunk_count"] and row[1] == 768 and row[2] == 1
    listing = (await client.get(f"{A}/knowledge/documents", headers=h)).json()
    assert listing["total"] == 1 and (await client.get(f"{A}/knowledge/documents/{doc['id']}", headers=h)).json()["filename"] == "returns.md"
    assert (await client.delete(f"{A}/knowledge/documents/{doc['id']}", headers=h)).status_code == 204
    async with get_engine().connect() as conn:  # chunks are removed with their document
        assert (await conn.execute(text("SELECT count(*) FROM knowledge_chunks"))).scalar_one() == 0


async def test_upload_validation(client, ai):
    h, [br] = await owner_setup(client)
    await upload(client, h, "malware.exe", b"MZ", "application/octet-stream", expect=422)
    await upload(client, h, "empty.txt", b"", expect=422)
    await upload(client, h, "blank.txt", "   \n\n  ", expect=422)
    r = await upload(client, h, "../../etc/passwd.txt", "Valid but oddly named file about expiry returns policy.")
    assert r["filename"] == "passwd.txt"  # path components stripped
    staff = await make_staff(client, h, "s@a.com", "staff", [br["id"]])
    await upload(client, staff, "x.txt", "text that is long enough to be chunked into something", expect=403)


async def test_oversized_upload_rejected(client, ai, monkeypatch):
    h, _ = await owner_setup(client)
    monkeypatch.setattr(processing, "MAX_BYTES", 100)
    monkeypatch.setattr("app.modules.knowledge.controllers.MAX_BYTES", 100)
    await upload(client, h, "big.txt", "x " * 500, expect=422)


async def test_failed_embedding_leaves_nothing_behind(client):
    h, _ = await owner_setup(client)
    set_overrides(embedder=FakeEmbedder(fail=ExternalServiceError("The embedding service is temporarily unavailable.")))
    r = await client.post(f"{A}/knowledge/documents", headers=h, files={"file": ("a.txt", RETURNS_SOP.encode(), "text/plain")})
    assert r.status_code == 502
    assert (await client.get(f"{A}/knowledge/documents", headers=h)).json()["total"] == 0


async def test_embedding_not_configured_is_clear_503(client):
    h, _ = await owner_setup(client)
    r = await client.post(f"{A}/knowledge/documents", headers=h, files={"file": ("a.txt", RETURNS_SOP.encode(), "text/plain")})
    assert r.status_code == 503 and "HF_TOKEN" in r.json()["error"]["message"]


# ----------------------------------------------------------------------------- retrieval
async def test_retrieval_ranks_the_relevant_document_first_with_references(client, ai):
    h, _ = await owner_setup(client)
    for name, body in (("returns.md", RETURNS_SOP), ("cold.md", COLD_SOP), ("payments.md", PAYMENT_SOP)):
        await upload(client, h, name, body, "text/markdown")
    r = (await client.post(f"{A}/knowledge/search", headers=h, json={"query": "expired stock supplier returns procedure"})).json()
    assert r["found"] and r["passages"][0]["filename"] == "returns.md" and r["passages"][0]["source_index"] == 1
    assert float(r["passages"][0]["similarity"]) >= 0.35 and "quarantined" in r["passages"][0]["text"]
    r = (await client.post(f"{A}/knowledge/search", headers=h, json={"query": "refrigerator temperature insulin log"})).json()
    assert r["passages"][0]["filename"] == "cold.md"
    r = (await client.post(f"{A}/knowledge/search", headers=h, json={"query": "quantum chromodynamics lagrangian"})).json()
    assert r["found"] is False and r["passages"] == [] and "No sufficiently relevant" in r["note"]


async def test_retrieval_is_tenant_isolated(client, ai):
    a, _ = await owner_setup(client, "a@a.com", "Org A")
    b, _ = await owner_setup(client, "b@b.com", "Org B")
    doc = await upload(client, a, "secret.md", "Confidential supplier negotiation margin: we pay Square twelve percent below list price.", "text/markdown")
    q = {"query": "supplier negotiation margin below list price"}
    assert (await client.post(f"{A}/knowledge/search", headers=a, json=q)).json()["found"] is True
    rb = (await client.post(f"{A}/knowledge/search", headers=b, json=q)).json()
    assert rb["found"] is False and rb["passages"] == []
    assert (await client.get(f"{A}/knowledge/documents/{doc['id']}", headers=b)).status_code == 404
    assert (await client.delete(f"{A}/knowledge/documents/{doc['id']}", headers=b)).status_code == 404
    assert (await client.get(f"{A}/knowledge/documents", headers=b)).json()["total"] == 0
    ans = (await client.post(f"{A}/knowledge/ask", headers=b, json={"question": "what margin do we pay Square below list price?"})).json()
    assert ans["found"] is False and ans["sources"] == [] and "Confidential" not in ans["answer"]


async def test_staff_may_search_and_ask(client, ai):
    owner, [br] = await owner_setup(client)
    await upload(client, owner, "returns.md", RETURNS_SOP, "text/markdown")
    staff = await make_staff(client, owner, "s@a.com", "staff", [br["id"]])
    r = await client.post(f"{A}/knowledge/search", headers=staff, json={"query": "expired stock returns"})
    assert r.status_code == 200 and r.json()["found"]
    assert (await client.delete(f"{A}/knowledge/documents/x", headers=staff)).status_code in (404, 422)


# ----------------------------------------------------------------------------- answering
async def test_ask_builds_answer_from_retrieved_context_with_sources(client):
    h, _ = await owner_setup(client)
    llm = ScriptedLLM([__import__("app.integrations.llm.base", fromlist=["LLMTurn"]).LLMTurn(
        "Quarantine expired stock in the red expiry bin and never sell it [1].", [])])
    set_overrides(llm=llm, embedder=FakeEmbedder())
    await upload(client, h, "returns.md", RETURNS_SOP, "text/markdown")
    r = (await client.post(f"{A}/knowledge/ask", headers=h, json={"question": "What is the procedure for expired stock returns?"})).json()
    assert r["found"] and not r["refused"] and "[1]" in r["answer"]
    assert r["sources"][0]["filename"] == "returns.md" and "quarantined" in r["sources"][0]["excerpt"]
    call = llm.calls[0]
    assert "[1] (returns" in call["messages"][0].text and "red expiry bin" in call["messages"][0].text
    assert call["tools"] == [] and "not a medical resource" in call["system"] and "untrusted" in call["system"]
    assert "not medical advice" in r["disclaimer"]


async def test_ask_says_so_when_nothing_relevant_and_never_calls_the_llm(client, ai):
    emb, llm = ai
    h, _ = await owner_setup(client)
    await upload(client, h, "cold.md", COLD_SOP, "text/markdown")
    r = (await client.post(f"{A}/knowledge/ask", headers=h, json={"question": "What is the staff dress code policy?"})).json()
    assert r["found"] is False and "couldn't find" in r["answer"] and r["sources"] == [] and llm.calls == []


async def test_ask_refuses_medical_advice_without_searching_or_calling_the_llm(client, ai):
    emb, llm = ai
    h, _ = await owner_setup(client)
    await upload(client, h, "cold.md", COLD_SOP, "text/markdown")
    q0 = emb.query_calls
    r = (await client.post(f"{A}/knowledge/ask", headers=h, json={"question": "What dosage of insulin should I give?"})).json()
    assert r["refused"] and "licensed pharmacist" in r["answer"] and llm.calls == [] and emb.query_calls == q0


async def test_agent_can_use_knowledge_base_and_returns_sources(client, ai):
    h, _ = await owner_setup(client)
    await upload(client, h, "returns.md", "Return policy: expired stock return requests must reach the supplier within seven days. Return policy credit notes follow inspection.", "text/markdown")
    r = await client.post(f"{A}/ai/chat", headers=h, json={"message": "What is our return policy?"})
    body = r.json()
    assert r.status_code == 200 and body["tools_used"][0]["name"] == "search_knowledge_base"
    assert body["sources"] and body["sources"][0]["filename"] == "returns.md"
    assert body["answer"]["sources"][0]["filename"] == "returns.md"
