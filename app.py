"""Local research-paper summarizer: Ollama + RAG.  Run: streamlit run app.py

CHUNKING RULES (how the PDF is divided)
 1. Divide at headings first, so two sections are never mixed in one chunk.
 2. Inside a section, divide at paragraphs; a very long paragraph at sentences.
 3. Summary chunks are large (fewer model calls). Search chunks are small (better matches).
 4. Neighbouring search chunks in a section overlap, so context is not lost.
 5. Every chunk remembers its section name and page number.
 6. The References / Bibliography section can be skipped.

ANSWER RULES: use only the paper's text, do not guess, keep numbers exact, give page numbers.
"""
import hashlib
import html
import io
import json
import re
from pathlib import Path

import chromadb
import markdown
import ollama
import pymupdf
import pymupdf4llm
import streamlit as st
from chromadb.config import Settings

import media

LLM = "llama3.1:8b"          # default chat model
EMBED = "nomic-embed-text"   # embedding model
SUMMARY_SIZE = 6000          # characters
SEARCH_SIZE, OVERLAP = 1500, 200
TOP_K = 5
RULES = ("Rules: use only the text given. Do not guess or add outside knowledge. "
         "Copy numbers, names and equations exactly. If something is missing, write 'Not stated'. ")

SAVE, NOTES = Path("summaries"), Path("notes")
HEADING = re.compile(r"^(?:#{1,6}\s+(.+)|\*\*([^*]{3,90})\*\*)\s*$")


PAPER_TASKS = {
    "Abstract": "Write an abstract in one or two paragraphs.",
    "Problem and contribution": "Explain the problem, the gap and the main contribution.",
    "Internal methodology": "Explain the method step by step: design, data, data flow, "
                            "algorithms, equations, parameters and how it was evaluated.",
    "Results": "Report the results and findings with exact numbers and comparisons.",
    "Limitations and future work": "List the limitations and future work.",
}
CV_TASKS = {
    "Profile": "Write a short professional profile of this person.",
    "Skills": "List the skills, grouped by type.",
    "Experience": "List each job with company, role, dates and main work.",
    "Projects": "List each project with what it does and the tools used.",
    "Education and certifications": "List the education and certifications.",
}
TYPES = {
    "📄 Research paper": (PAPER_TASKS, ["What problem does it solve?", "Explain the methodology",
                                        "Which data was used?", "What are the main results?"]),
    "👤 CV / Resume": (CV_TASKS, ["What are the technical skills?", "Which projects are listed?",
                                  "What is the latest job?", "What is the education?"]),
}
BANNER = """
<div style="background:linear-gradient(120deg,#1e3a8a,#6d28d9,#db2777);padding:26px 30px;
            border-radius:16px;color:white;margin-bottom:18px">
  <div style="font-size:2rem;font-weight:700">📚 Research Paper Summarizer</div>
  <div style="opacity:.9">Upload a PDF • Get a detailed summary • Ask questions</div>
  <div style="margin-top:10px;font-size:.85rem">🔒 Runs locally &nbsp; 🦙 Ollama &nbsp; 🔎 RAG</div>
</div>
"""


def ask(model, prompt):
    r = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}],
                    options={"num_ctx": 8192, "temperature": 0.1})
    return r["message"]["content"]


def ask_saved(model, prompt):
    """Save every result on disk, so a stopped run continues where it left off."""
    path = NOTES / (hashlib.sha256((model + prompt).encode()).hexdigest() + ".txt")
    if path.exists():
        return path.read_text(encoding="utf-8")
    out = ask(model, prompt)
    path.write_text(out, encoding="utf-8")
    return out


def embed(texts):
    out = []
    for i in range(0, len(texts), 32):   # small batches, easier on the CPU
        out += ollama.embed(model=EMBED, input=texts[i:i + 32])["embeddings"]
    return out


def read_pdf(data, first, last):
    """Return [(page_number, markdown_text)] for the chosen pages."""
    numbers = list(range(first - 1, last))
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        pages = pymupdf4llm.to_markdown(doc, pages=numbers, page_chunks=True)
    return [(n + 1, p["text"]) for n, p in zip(numbers, pages)]


def sections(pages, skip_refs):
    """Rule 1 and 6: group paragraphs under their heading."""
    name, out = "Start", []
    for page, text in pages:
        for block in re.split(r"\n\s*\n", text):
            block = block.strip()
            if not block:
                continue
            first_line, _, rest = block.partition("\n")
            m = HEADING.match(first_line)
            if m:
                name = (m.group(1) or m.group(2)).strip(" *_")
                block = rest.strip()
            if skip_refs and re.match(r"^[\d.\s]*(references|bibliography)\b", name, re.I):
                continue
            if block:
                out.append((name, page, block))
    return out


def pieces(text, size):
    """Rule 2: cut a long paragraph at sentence ends."""
    while len(text) > size:
        cut = text.rfind(". ", 0, size)
        cut = cut + 1 if cut > size // 2 else size
        yield text[:cut].strip()
        text = text[cut:].strip()
    if text:
        yield text


def make_chunks(blocks, size, overlap=0, keep_sections=True):
    chunks, cur = [], None
    for name, page, block in blocks:
        for part in pieces(block, size - overlap):
            new_section = cur and keep_sections and cur["section"] != name
            if cur and (new_section or len(cur["text"]) + len(part) > size):
                chunks.append(cur)
                tail = "" if new_section or not overlap else cur["text"][-overlap:]
                cur = {"section": name, "page": page, "text": tail}
            cur = cur or {"section": name, "page": page, "text": ""}
            cur["text"] += "\n\n" + part
    if cur:
        chunks.append(cur)
    return chunks


def label(c):
    return f"[page {c['page']} | {c['section']}]\n{c['text'].strip()}"


def index(db, doc_id, chunks):
    col = db.get_or_create_collection(doc_id)
    if col.count() != len(chunks):
        texts = [label(c) for c in chunks]
        col.upsert(ids=[str(i) for i in range(len(chunks))], documents=texts,
                   embeddings=embed(["search_document: " + t for t in texts]))


def summarize(model, chunks, bar, tasks):
    notes = []
    for i, c in enumerate(chunks):
        bar.progress(i / len(chunks), text=f"Step 3 of 3: reading part {i + 1}/{len(chunks)}")
        notes.append(ask_saved(model,
            "Take detailed notes from this part of a document. Keep the abstract, problem, "
            "method steps, algorithms, equations, data, numbers, results, limitations and "
            "page numbers. " + RULES + "\n\n" + label(c)))

    while len(notes) > 1 and sum(map(len, notes)) > 16000:
        bar.progress(1.0, text=f"Merging {len(notes)} notes...")
        notes = [ask_saved(model, "Merge these notes. Remove repeats, keep technical details, "
                           "numbers and page numbers. Be shorter than the input. " + RULES +
                           "\n\n" + "\n\n".join(notes[i:i + 3]))
                 for i in range(0, len(notes), 3)]
    all_notes = "\n\n".join(notes)

    out = []
    for title, task in tasks.items():
        bar.progress(1.0, text=f"Writing: {title}")
        out.append(f"## {title}\n\n" + ask_saved(model, f"{task} {RULES}Start directly with the content. No introduction, "
                                                    f"and do not mention notes or rules.\n\n{all_notes}"))
    return "\n\n".join(out)


def answer(model, col, question):
    hits = col.query(query_embeddings=embed(["search_query: " + question]),
                     n_results=min(TOP_K, col.count()))
    context = "\n---\n".join(hits["documents"][0])
    return ask(model, f"Answer the question. {RULES}Mention the page numbers you used.\n\n"
                      f"Context:\n{context}\n\nQuestion: {question}")


def make_slides(model, summary):
    """One slide per summary section, with short points written by the model."""
    slides = []
    parts = re.split(r"^## (.+)$", summary, flags=re.M)
    for title, body in zip(parts[1::2], parts[2::2]):
        reply = ask_saved(model, "Turn this text into 3 to 4 short presentation points, at most "
                          "18 words each. One point per line, starting with '- '. No heading. "
                          + RULES + "\n\n" + body)
        points = [media.plain(line) for line in reply.splitlines()
                  if re.match(r"\s*([-*•]|\d+\.)\s", line)]
        points = points or [media.plain(x) for x in re.split(r"(?<=\.)\s+", body.strip())[:3]]
        slides.append((title.strip(), [p.lstrip("• ") for p in points[:4]]))
    return slides


def to_html(title, summary):
    # escape first, so any HTML found inside a PDF is shown as text and never runs
    body = markdown.markdown(html.escape(summary, quote=False), extensions=["tables", "sane_lists"])
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            '<style>body{font-family:sans-serif;max-width:800px;margin:40px auto;padding:0 16px;'
            'line-height:1.6}</style></head>'
            f'<body><h1>{html.escape(title)}</h1>{body}</body></html>')


def to_pdf(page_html):
    buf = io.BytesIO()
    story, writer = pymupdf.Story(page_html), pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("a4")
    more = True
    while more:
        device = writer.begin_page(page)
        more, _ = story.place(page + (50, 50, -50, -50))
        story.draw(device)
        writer.end_page()
    writer.close()
    return buf.getvalue()


def to_json(info, summary):
    found = re.split(r"^## (.+)$", summary, flags=re.M)
    info["sections"] = {t.strip(): body.strip() for t, body in zip(found[1::2], found[2::2])}
    return json.dumps(info, indent=2, ensure_ascii=False)


st.set_page_config(page_title="Paper Summarizer", page_icon="📚", layout="wide")
st.markdown(BANNER, unsafe_allow_html=True)   # fixed text only, never PDF or model text

try:
    installed = [m.model for m in ollama.list().models]
except Exception:
    st.error("Ollama is not running. Open the Ollama app, then refresh this page.")
    st.stop()
chat_models = [m for m in installed if "embed" not in m]
if not chat_models or not any(m.startswith(EMBED) for m in installed):
    st.error(f"Models missing. Run: ollama pull {LLM}  and  ollama pull {EMBED}")
    st.stop()

st.sidebar.header("⚙️ Settings")
model = st.sidebar.selectbox("🧠 Model", chat_models,
                             index=chat_models.index(LLM) if LLM in chat_models else 0)
kind = st.sidebar.radio("🗂️ Document type", list(TYPES))
tasks, quick = TYPES[kind]
skip_refs = st.sidebar.checkbox("✂️ Skip References section", value=True)
st.sidebar.info("💾 Finished parts are saved, so a stopped run can continue.")
SAVE.mkdir(exist_ok=True)
NOTES.mkdir(exist_ok=True)
db = chromadb.PersistentClient(path="./db", settings=Settings(anonymized_telemetry=False))

files = st.file_uploader("📤 Upload PDFs", type="pdf", accept_multiple_files=True) or []
if not files:
    a, b, c = st.columns(3)
    a.info("**1. 📤 Upload**\n\nAdd one or more PDFs.")
    b.info("**2. ✨ Summarize**\n\nPick pages and start.")
    c.info("**3. 💬 Ask**\n\nQuestion your document.")

for f in files:
    data = f.getvalue()
    file_id = hashlib.sha256(data).hexdigest()[:20]
    st.divider()
    st.header(f"📄 {f.name}")
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        total = doc.page_count
    left, mid, right = st.columns(3)
    left.metric("📑 Total pages", total)
    first = mid.number_input("From page", 1, total, 1, key="f" + file_id)
    last = right.number_input("To page", 1, total, total, key="l" + file_id)
    if first > last:
        st.warning("'From page' must not be after 'To page'.")
        continue

    doc_id = f"p{file_id}-{first}-{last}-{int(skip_refs)}"
    tag = "" if tasks is PAPER_TASKS else "-cv"
    saved = SAVE / f"{doc_id}-{re.sub(r'[^A-Za-z0-9]', '_', model)}{tag}.md"
    past = SAVE / f"{doc_id}.history.json"

    if st.button("✨ Summarize", key="s" + doc_id, type="primary"):
        with st.spinner("Step 1 of 3: reading the PDF..."):
            pages = read_pdf(data, first, last)
        blocks = sections(pages, skip_refs)
        if sum(len(b[2]) for b in blocks) < 500:
            st.error("Very little text found. It may be a scanned PDF; run OCR first.")
        else:
            with st.spinner("Step 2 of 3: indexing for questions..."):
                index(db, doc_id, make_chunks(blocks, SEARCH_SIZE, OVERLAP))
            # small sections are packed together here to reduce model calls
            big = make_chunks([(n, p, f"({n}, page {p}) {t}") for n, p, t in blocks],
                              SUMMARY_SIZE, keep_sections=False)
            bar = st.progress(0.0)
            saved.write_text(summarize(model, big, bar, tasks), encoding="utf-8")
            bar.empty()
            st.toast("Summary ready!", icon="🎉")

    if not saved.exists():
        continue
    summary = saved.read_text(encoding="utf-8")
    history = json.loads(past.read_text(encoding="utf-8")) if past.exists() else []
    tab_sum, tab_ask, tab_listen, tab_video, tab_down = st.tabs(
        ["📝 Summary", "💬 Ask", "🔊 Listen", "🎬 Slides & Video", "⬇️ Download"])

    with tab_sum:
        st.markdown(summary)

    with tab_ask:
        question = None
        st.caption("⚡ Quick questions")
        for i, (col, text) in enumerate(zip(st.columns(len(quick)), quick)):
            if col.button(text, key=f"quick{i}{doc_id}{tag}", use_container_width=True):
                question = text
        with st.form("form" + doc_id, clear_on_submit=True):
            typed = st.text_input("✍️ Your question", key="q" + doc_id)
            voice = st.audio_input("🎙️ Or record your question", key="mic" + doc_id)
            if st.form_submit_button("🚀 Ask", type="primary"):
                question = typed.strip()
                if not question and voice:
                    try:
                        with st.spinner("🎧 Converting your speech to text..."):
                            question = media.transcribe(voice.getvalue())
                    except Exception as e:
                        st.error(f"Speech to text failed: {e}")
        if question:
            col = db.get_or_create_collection(doc_id)
            if col.count() == 0:
                st.warning("This PDF is not indexed yet. Click Summarize first.")
            else:
                with st.spinner("🔎 Searching the document and writing the answer..."):
                    history.append({"question": question, "answer": answer(model, col, question)})
                past.write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")

        if history:
            st.subheader(f"🕘 History ({len(history)}) - newest first")
            undo, clear = st.columns(2)
            if undo.button("↩️ Remove last", key="undo" + doc_id):
                history.pop()                      # LIFO: last in, first out
                past.write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")
                st.rerun()
            if clear.button("🗑️ Clear all", key="clear" + doc_id):
                past.unlink(missing_ok=True)
                st.rerun()
            for n in range(len(history), 0, -1):
                item = history[n - 1]
                with st.expander(f"❓ {n}. {item['question']}", expanded=n == len(history)):
                    st.markdown(item["answer"])

    stamp = hashlib.sha256(summary.encode()).hexdigest()[:12]   # changes if summary changes

    with tab_listen:
        part = st.selectbox("🎯 What to read", ["Full summary"] + re.findall(r"^## (.+)$", summary, re.M),
                            key="part" + doc_id)
        rate = st.slider("⏩ Speed", 120, 230, 170, key="rate" + doc_id)
        akey = f"audio-{stamp}-{part}-{rate}"
        if st.button("🔊 Create audio", key="mk" + doc_id, type="primary"):
            text = summary
            if part != "Full summary":
                text = part + ".\n" + summary.split(f"## {part}", 1)[1].split("\n## ", 1)[0]
            try:
                with st.spinner("Creating audio..."):
                    st.session_state[akey] = media.audio_bytes(text, rate)
            except Exception as e:
                st.error(f"Audio failed: {e}")
        if akey in st.session_state:
            st.audio(st.session_state[akey], format="audio/mp3")
            st.download_button("⬇️ Download MP3", st.session_state[akey], mime="audio/mpeg",
                               file_name=f"{Path(f.name).stem}.mp3", key="dl" + akey, on_click="ignore")

    with tab_video:
        layout = st.radio("📐 Layout", list(media.SIZES), horizontal=True, key="lay" + doc_id)
        vkey, skey = f"video-{stamp}-{layout}", f"slides-{stamp}"
        if st.button("🎬 Create slides and video", key="vid" + doc_id, type="primary"):
            try:
                with st.spinner("Writing slide points..."):
                    st.session_state[skey] = make_slides(model, summary)
                bar = st.progress(0.0)
                st.session_state[vkey] = media.make_video(
                    st.session_state[skey], layout, lambda v, t: bar.progress(v, text=t))
                bar.empty()
            except Exception as e:
                st.error(f"Video failed: {e}")
        if skey in st.session_state:
            st.download_button("📊 Download PowerPoint", media.make_pptx(st.session_state[skey]),
                               file_name=f"{Path(f.name).stem}.pptx", key="ppt" + doc_id,
                               on_click="ignore")
        if vkey in st.session_state:
            st.video(st.session_state[vkey])
            st.download_button("⬇️ Download MP4", st.session_state[vkey], mime="video/mp4",
                               file_name=f"{Path(f.name).stem}.mp4", key="dlv" + doc_id,
                               on_click="ignore")

    with tab_down:
        name = Path(f.name).stem
        page_html = to_html(name, summary)
        info = {"file": f.name, "from_page": first, "to_page": last, "questions": history}
        outputs = [("📝 Markdown", summary, "md", "text/markdown"),
                   ("📕 PDF", to_pdf(page_html), "pdf", "application/pdf"),
                   ("🌐 HTML", page_html, "html", "text/html"),
                   ("🧩 JSON", to_json(info, summary), "json", "application/json")]
        for col, (label_, content, ext, mime) in zip(st.columns(4), outputs):
            col.download_button(label_, content, file_name=f"{name}_summary.{ext}", mime=mime,
                                key=ext + doc_id, on_click="ignore", use_container_width=True)
