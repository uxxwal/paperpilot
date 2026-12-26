
from dataclasses import dataclass

import psycopg
from pgvector.psycopg import register_vector

from paperpilot.embed import embed_query

RRF_K = 60  # standard constant from the RRF paper (Cormack et al., 2009)


@dataclass
class Hit:
    chunk_id: int
    paper_id: int
    title: str
    page: int
    text: str
    score: float


# ---------------------------------------------------------------------------
# 1. Vector search: nearest chunks by meaning
# ---------------------------------------------------------------------------
def vector_search(conn: psycopg.Connection, question: str, k: int = 20) -> list[int]:
    """Return chunk ids, best first, by cosine distance to the question."""
    register_vector(conn)
    q = embed_query(question)
    rows = conn.execute(
        "SELECT id FROM chunks ORDER BY embedding <=> %s LIMIT %s",
        (q, k),
    ).fetchall()
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# 2. Keyword search: chunks containing the question's words
# ---------------------------------------------------------------------------
def keyword_search(conn: psycopg.Connection, question: str, k: int = 20) -> list[int]:
    """Return chunk ids, best first, by full-text rank.

    Your `tsv` column is already a GENERATED to_tsvector('english', text) with a GIN index.
    """
    rows = conn.execute(
       
        """
        SELECT id FROM chunks
        WHERE tsv @@ websearch_to_tsquery('english', %s)
        ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', %s)) DESC
        LIMIT %s
        """,
        (question, question, k),
    ).fetchall()
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# 3. Reciprocal Rank Fusion
# ---------------------------------------------------------------------------
def rrf(rankings: list[list[int]], k: int = RRF_K) -> dict[int, float]:
    """Fuse several best-first rankings of ids into one score per id.

    score(id) = sum over rankings of 1 / (k + rank), with rank starting at 1.
    An id missing from a ranking simply gets nothing from it.
    """
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1/(k + rank)
    return scores



def hybrid_search(
    conn: psycopg.Connection, question: str, k: int = 5, mode: str = "hybrid") -> list[Hit]:
    """mode is 'vector', 'keyword' or 'hybrid'. Returns the top k Hits, best first."""
    if mode == "vector":
        rankings = [vector_search(conn, question)]
    elif mode == "keyword":
        rankings = [keyword_search(conn, question)]
    elif mode == "hybrid":
        rankings = [
            vector_search(conn, question),
            keyword_search(conn, question),
        ]
    else:
        raise ValueError(f"Unknown mode: {mode}")
    scores = rrf(rankings)
    top_ids = sorted(scores, key=scores.get, reverse=True)[:k]

    rows = conn.execute(
        """SELECT c.id, c.paper_id, p.title, c.page, c.text
        FROM chunks c JOIN papers p ON c.paper_id = p.id
        WHERE c.id = ANY(%s)""",
        (top_ids,),
    ).fetchall()

    hits = [
        Hit(
            chunk_id=row[0],
            paper_id=row[1],
            title=row[2],
            page=row[3],
            text=row[4],
            score=scores[row[0]],
        )
        for row in rows
    ]
    return sorted(hits, key=lambda h: h.score, reverse=True)
