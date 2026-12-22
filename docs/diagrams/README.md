# Diagrams

Hand-drawn architecture pictures made with `/architecture-diagram <what to draw>`, for example `/architecture-diagram the full project` or `/architecture-diagram the retrieval component`.

Each folder holds:
- `NN-name.jpg`: the pictures, in reading order;
- `README.md`: a short plain-English explanation that embeds the pictures;
- `diagrams.json`: the source the pictures are drawn from;
- `NN-name.excalidraw`: editable copies (open at https://excalidraw.com).

| Folder | What it shows | Pictures | Updated |
|---|---|---|---|
| [full-project](full-project/README.md) | whole system: three loops, deployment, ingestion, versions, answering, retrieval, guardrails, caches, evaluation, modules | 11 | 2026-12-19 |
| [crawler](crawler/README.md) | the crawler (C0 and C1): timer to saved files, one URL's journey, its rules and what it keeps | 3 | 2026-12-19 |
| [files-to-chunks](files-to-chunks/README.md) | HTML, PDF (text and scanned), DOCX and XLSX to document tree, checks, clean and label, chunks and context headers, with a worked example | 7 | 2026-12-19 |
| [ocr-route](ocr-route/README.md) | how PDFs get read: a bulk GPU run over every stored PDF, then the MinerU API for every new PDF, PyMuPDF as checker | 3 | 2026-12-19 |
| [parser](parser/README.md) | the parser (C2): one saved file to a document tree, the text-PDF reader inside, and what is tidied, saved and reported | 3 | 2026-12-22 |
