# PaperPilot

Search your own research papers by meaning and by keyword.

Upload PDFs through an API. PaperPilot splits them into passages, stores them in Postgres, and returns the passages that best match your question, with the paper title and page number.

## What works today

- **Upload:** PDFs are processed in the background, so the upload request returns straight away
- **No duplicates:** the same file is never stored twice (SHA-256 hash)
- **Recovery:** papers interrupted by a restart are picked up again when the server starts
- **Clear failures:** a paper that can't be read is marked `FAILED` with the reason, for example a scanned PDF with no text
- **Search:** vector, keyword or hybrid

**Next:** answers with citations. This is not built yet.

## How it works

```
PDF -> extract text -> split into chunks -> embed -> Postgres + pgvector
                                                            |
question -> vector search  --+                              |
                             +-- reciprocal rank fusion <---+
question -> keyword search --+            |
                                          v
                              best passages, with page numbers
```

| Step | How |
|---|---|
| Extract | PyMuPDF, page by page |
| Chunk | 250 words with a 40-word overlap, never crossing a page, so every result has an exact page number |
| Embed | `BAAI/bge-small-en-v1.5` (384 dimensions), runs locally |
| Vector search | pgvector, cosine distance, HNSW index |
| Keyword search | Postgres full-text search, GIN index |
| Combine | Reciprocal rank fusion, k = 60 |

**Why hybrid?** Vector search finds passages that mean the same thing in different words. Keyword search finds exact terms, such as a model or dataset name. Their scores aren't on the same scale, so reciprocal rank fusion combines the two lists by rank instead.

## Run it

You need Python 3.13+, [uv](https://docs.astral.sh/uv/) and Docker.

```bash
git clone https://github.com/uxxwal/paperpilot.git
cd paperpilot
uv sync

# start Postgres and create the tables
docker compose up -d
docker compose exec -T db psql -U paperpilot -d paperpilot < sql/schema.sql

# tell the app where the database is
echo "DATABASE_URL=postgresql://paperpilot:paperpilot@localhost:5432/paperpilot" > .env

# start the API
uv run uvicorn paperpilot.api:app
```

The interactive API docs are at http://localhost:8000/docs. The embedding model downloads the first time it is used.

## Use it

```bash
# upload a paper
curl -F "file=@paper.pdf" -F "title=My paper" http://localhost:8000/papers

# check whether it has finished processing
curl http://localhost:8000/papers/1

# search
curl "http://localhost:8000/search?q=how+does+attention+work&k=5&mode=hybrid"
```

| Endpoint | What it does |
|---|---|
| `POST /papers` | Upload a PDF with a title |
| `GET /papers` | List papers and their status |
| `GET /papers/{id}` | Get one paper |
| `GET /search` | Search. `q` is the question, `k` the number of results, `mode` is `hybrid`, `vector` or `keyword` |
| `GET /health` | Health check |

## Tests

```bash
uv run pytest
```

The chunking and rank fusion tests need no database. `tests/test_db.py` needs Postgres running.

## Limits

- Scanned PDFs are not supported, because there is no OCR
- Papers are processed one at a time
- There is no login, so run it locally only
- Search quality has not been measured on a benchmark yet
