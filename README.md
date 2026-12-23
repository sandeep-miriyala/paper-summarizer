# Research Paper Summarizer (Local RAG with Ollama)

Upload research paper PDFs and get a detailed summary of each one, then ask questions about them. After setup, everything runs on your own computer, so your papers are not sent to a cloud service.

## Features

- Upload one or more PDF files
- Detailed summary: Abstract, Problem and contribution, Internal methodology, Results, Limitations and future work
- Question answering over each paper (RAG)
- Model selection from the sidebar
- Listen to summaries and download MP3 (offline text to speech)
- Ask questions by voice (offline speech to text; the Whisper model downloads once)
- Narrated MP4 videos (16:9 or 9:16 reel) and PowerPoint slides
- Linux only: install `espeak-ng` for text to speech
- Two document types: Research paper and CV / Resume
- One-click questions and question history (newest first), with remove last and clear all
- Page range selection and optional skipping of the References section
- Resumes a stopped run from the last finished part
- Summaries saved locally; download as Markdown, PDF, HTML or JSON

## Tech stack

| Part | Tool |
|---|---|
| UI | Streamlit |
| LLM | Ollama (`llama3.1:8b`) |
| Embeddings | Ollama (`nomic-embed-text`) |
| Vector database | ChromaDB |
| PDF reading | PyMuPDF4LLM |

## How it works

```
PDF -> Markdown text -> chunks -+-> notes from every chunk -> merge -> section summaries
                                +-> embeddings -> ChromaDB -> question answering
```

The summary reads **every chunk** of the selected pages (map-reduce). Questions use RAG, which retrieves the 5 most relevant chunks.

## Chunking rules

1. Divide at headings first.
2. Then at paragraphs; long paragraphs at sentences.
3. Large chunks (6000 characters) for summaries, small chunks (1500) for search.
4. Search chunks in the same section overlap by 200 characters.
5. Each chunk keeps its section name and page number.
6. The References section can be skipped.

Heading detection depends on how the PDF is formatted, so section names may not always be correct.

## Requirements

- Python 3.10 or newer
- [Ollama](https://ollama.com)
- Several GB of free disk space for the models
- Internet for the first setup

## Quick start

### 1. Clone the repository

```bash
git clone https://github.com/sandeep-miriyala/paper-summarizer.git
cd paper-summarizer
```

### 2. Run

Windows (PowerShell):

```powershell
.\run.bat
```

Mac or Linux:

```bash
sh run.sh
```

The app opens at http://localhost:8501

## Manual setup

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
streamlit run app.py --browser.gatherUsageStats false
```

## Usage

1. Choose a model in the sidebar.
2. Upload one or more PDFs.
3. Click **Summarize** under a paper.
4. Read or download the summary.
5. Type a question under **Ask about this paper** and click **Ask**.

## Project structure

```
paper-summarizer/
├── app.py              # Streamlit UI, summarization and RAG
├── media.py            # audio, speech to text, slides and video
├── requirements.txt    # Python libraries
├── run.bat             # Windows start script
├── run.sh              # Mac/Linux start script
├── README.md
├── .gitignore
├── db/                 # created at runtime (vector database)
├── notes/              # created at runtime (finished parts, for resume)
└── summaries/          # created at runtime (saved summaries)
```

## Configuration

Edit these values at the top of `app.py`:

| Setting | Default | Meaning |
|---|---|---|
| `LLM` | `llama3.1:8b` | Default chat model |
| `EMBED` | `nomic-embed-text` | Embedding model |
| `SUMMARY_SIZE` | `6000` | Summary chunk size in characters |
| `SEARCH_SIZE` | `1500` | Search chunk size in characters |
| `OVERLAP` | `200` | Overlap between search chunks |
| `TOP_K` | `5` | Chunks used to answer a question |

## Troubleshooting

| Problem | Fix |
|---|---|
| Ollama is not running | Open the Ollama app, or run `ollama serve` |
| Models missing | Run the two `ollama pull` commands |
| `python` or `ollama` not recognized | Install it, then reopen the terminal |
| Slow or out of memory | Run `ollama pull llama3.2:3b` and select it in the sidebar |
| Very little text found | The PDF is probably scanned; run OCR first |

## Limitations

- Local models can get numbers and equations wrong, so verify them against the PDF.
- Figures are not analyzed, and complex tables may be read incorrectly.
- Long papers take a long time without a GPU.
- Saved results are reused for the same PDF and model. Delete `notes/` and `summaries/` to start fresh.
