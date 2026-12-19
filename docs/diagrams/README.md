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
