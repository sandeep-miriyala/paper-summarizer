# 📚 Research Paper Summarizer

**Local RAG app for research papers and CVs, built with Ollama, ChromaDB and Streamlit.**

Upload PDFs, get a section-wise summary, ask questions by text or voice, and turn the summary into audio, slides or a narrated video. The AI models run on your own computer.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-ff4b4b)
![Ollama](https://img.shields.io/badge/LLM-Ollama-black)

---

## ✨ Features

| Area | What you get |
|---|---|
| 📝 Summaries | Research paper or CV / Resume headings, page range, optional skipping of References |
| 💬 Q&A | RAG answers, quick questions, voice input, history (newest first) |
| 🔊 Audio | Listen to the full summary or one section, download MP3 |
| 🎬 Presentation | PowerPoint with speaker notes, narrated MP4 (16:9 or 9:16) |
| ⬇️ Export | Markdown, PDF, HTML, JSON |
| 💾 Resume | A stopped run continues from the last finished part |

**Summary headings**

- **Research paper:** Abstract, Problem and contribution, Internal methodology, Results, Limitations and future work
- **CV / Resume:** Profile, Skills, Experience, Projects, Education and certifications

## 🧠 How it works

```mermaid
flowchart LR
    A[PDF] --> B[Markdown text]
    B --> C[Chunks by heading and paragraph]
    C --> D[Notes from every chunk] --> E[Merge] --> F[Section summaries]
    C --> G[Embeddings] --> H[(ChromaDB)] --> I[Question answering]
```

- **Summaries** use map-reduce, so every chunk of the selected pages is read (except skipped References).
- **Questions** use RAG, which retrieves the 5 most relevant chunks.

### Chunking rules

1. Divide at headings first, then paragraphs, then sentences.
2. Summaries use large chunks (6000 characters); search uses small ones (1500).
3. Search chunks within a section overlap by 200 characters.
4. Each chunk keeps its section name and page number.

## 🛠️ Tech stack

| Part | Tool |
|---|---|
| UI | Streamlit |
| LLM | Ollama (`llama3.1:8b` or `llama3.2:3b`) |
| Embeddings | Ollama (`nomic-embed-text`) |
| Vector database | ChromaDB |
| PDF reading | PyMuPDF4LLM |
| Text to speech | pyttsx3 |
| Speech to text | faster-whisper |
| Video and slides | Pillow, FFmpeg, python-pptx |

## 📋 Requirements

- Python 3.10 or newer
- [Ollama](https://ollama.com)
- Several GB of free disk space for models and libraries
- Internet for the first setup
- A GPU is optional; on CPU only, long PDFs can take hours
- Linux only: `espeak-ng` for text to speech

## 🚀 Quick start

```bash
git clone https://github.com/sandeep-miriyala/paper-summarizer.git
cd paper-summarizer
```

Open Ollama, then run:

| System | Command |
|---|---|
| Windows (PowerShell) | `.\run.bat` |
| Mac or Linux | `sh run.sh` |

Open http://localhost:8501

<details>
<summary><b>Manual setup</b></summary>

```bash
ollama pull llama3.1:8b
ollama pull nomic-embed-text
python -m venv venv
```

Activate the environment:

```powershell
venv\Scripts\activate          # Windows
```

```bash
source venv/bin/activate       # Mac or Linux
```

Install and start:

```bash
pip install -r requirements.txt
streamlit run app.py --server.address localhost --browser.gatherUsageStats false
```

</details>

**Low memory?** Run `ollama pull llama3.2:3b` and select it in the sidebar. It is faster but can make more mistakes.

## 📖 Usage

1. Choose the **model** and **document type** in the sidebar. Check them again after a page refresh.
2. Upload PDFs and choose the page range.
3. Click **✨ Summarize**.
4. Use the tabs: **Summary**, **Ask**, **Listen**, **Slides & Video**, **Download**.

## 📁 Project structure

```
paper-summarizer/
├── app.py              # UI, summarization and RAG
├── media.py            # audio, speech to text, slides and video
├── requirements.txt    # Python libraries
├── run.bat             # Windows start script
├── run.sh              # Mac/Linux start script
├── README.md
├── .gitignore
├── db/                 # created at runtime: search index
├── notes/              # created at runtime: finished parts
└── summaries/          # created at runtime: summaries and question history
```

## ⚙️ Configuration

Edit these values at the top of `app.py`:

| Setting | Default | Meaning |
|---|---|---|
| `LLM` | `llama3.1:8b` | Default chat model |
| `EMBED` | `nomic-embed-text` | Embedding model |
| `SUMMARY_SIZE` | `6000` | Summary chunk size (characters) |
| `SEARCH_SIZE` | `1500` | Search chunk size (characters) |
| `OVERLAP` | `200` | Overlap between search chunks |
| `TOP_K` | `5` | Chunks used to answer a question |

## 🔒 Privacy

- PDF processing and AI models run locally. The first setup downloads libraries and models, and the first voice question downloads the speech model.
- Text from your PDFs is saved in `db/`, `notes/` and `summaries/`. These folders and `*.pdf` are in `.gitignore`.
- The app has **no login**. Keep it on `localhost` and do not expose it to the internet.

## 🩺 Troubleshooting

| Problem | Fix |
|---|---|
| Ollama is not running | Open the Ollama app, or run `ollama serve` |
| Models missing | Run the two `ollama pull` commands above |
| `python` or `ollama` not recognized | Install it, then reopen the terminal |
| Slow or out of memory | Close other apps and use `llama3.2:3b` |
| Very little text found | The PDF is probably scanned; it needs OCR |
| `RapidOCR is missing` warning | Safe to ignore for PDFs with selectable text |
| `ConnectionResetError` on Windows | Usually appears after a browser refresh; the app keeps running |

## ⚠️ Limitations

- Local models can get facts, numbers and equations wrong. Verify against the original PDF.
- Figures are not analyzed, and complex tables may be read incorrectly.
- Speech uses the voices installed on your system.
- Saved results are reused for the same PDF, pages, model and document type. Delete `notes/` and `summaries/` to start fresh.

## 🗺️ Roadmap

- [ ] Compare methodology and results across papers
- [ ] Process a whole folder of PDFs
- [ ] Show the source passage under each answer
- [ ] Better offline voices
- [ ] Telugu and Hindi summaries
