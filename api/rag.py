"""RAG composer — retrieve → assemble → generate → cite → grounding check.

Per the Evaluation Methodology Rule, the grounding criterion is:
`len(citations) > 0` is required when `answer` is not the empty-
retrieval sentinel. Every cited `chunk_id` must correspond to a
chunk in the top-`k` retrieved from Weaviate.

The generator call uses `do_sample=False` so retrieval and metric
reproducibility hold across runs.
"""
import re
from typing import Tuple

PROMPT_TEMPLATE = """\
You are answering a recipe question. Use ONLY the numbered sources below.
Cite each claim with the source number in square brackets, e.g. [1].
If the sources do not contain the answer, say: I cannot answer this from the available sources.

Sources:
{sources}

Question: {question}
Answer:"""

SENTINEL = "I cannot answer this from the available sources"
CITATION_PATTERN = re.compile(r"\[(\d+)\]")


def assemble_prompt(question: str, chunks: list[dict]) -> Tuple[str, dict[int, dict]]:
    """Number the retrieved chunks 1..k and substitute into the prompt template.

    Returns (prompt_str, {citation_index: chunk_dict}).
    """
    
    numbered = {}

    source_lines = []

    for idx, chunk in enumerate(chunks, start=1):
        numbered[idx] = chunk
        source_lines.append(f"[{idx}] {chunk['text']}")

    prompt = PROMPT_TEMPLATE.format(
        sources="\n".join(source_lines),
        question=question,
    )

    return prompt, numbered


def extract_citations(answer: str, numbered: dict[int, dict]) -> list[dict]:
    """Pull [N]-style markers from `answer` and resolve to retrieved chunks.

    Each return value is shaped {"chunk_id": int, "score": float}. Only
    indices that are present in `numbered` are returned; duplicates are
    de-duplicated.
    """
    
    citations = []
    seen = set()

    for match in CITATION_PATTERN.finditer(answer):
        idx = int(match.group(1))

        if idx in seen:
            continue

        if idx not in numbered:
            continue

        seen.add(idx)

        chunk = numbered[idx]

        citations.append(
            {
                "chunk_id": chunk["chunk_id"],
                "score": chunk["score"],
            }
        )

    return citations


def compose_rag(question: str, embedder, weaviate_client, generator, k: int = 4) -> dict:
    """Run the four-stage RAG pipeline.

    Returns a dict {"answer": str, "citations": list[dict], "confidence": float}.

    Grounding contract:
    - If Weaviate returns zero chunks → return SENTINEL with citations=[]
      and confidence=0.0.
    - If the generator returns text with no resolvable citation
      markers → also return SENTINEL with citations=[] and
      confidence=0.0. (This is the "refuse rather than hallucinate"
      rule the autograder enforces.)
    """
    
    vector = embedder.encode(question).tolist()

    result = (
        weaviate_client.query
        .get("Chunk", ["text", "chunk_id"])
        .with_near_vector({"vector": vector})
        .with_additional(["distance"])
        .with_limit(k)
        .do()
    )

    retrieved = result["data"]["Get"]["Chunk"]

    if not retrieved:
        return {
            "answer": SENTINEL,
            "citations": [],
            "confidence": 0.0,
        }

    chunks = []

    for item in retrieved:
        distance = item["_additional"]["distance"]

        chunks.append(
            {
                "text": item["text"],
                "chunk_id": item["chunk_id"],
                "score": max(0.0, min(1.0, 1.0 - distance)),
            }
        )

    prompt, numbered = assemble_prompt(question, chunks)

    raw = generator(
        prompt,
        max_new_tokens=256,
        do_sample=False,
    )[0]["generated_text"]

    citations = extract_citations(raw, numbered)

    if not citations:
        return {
            "answer": SENTINEL,
            "citations": [],
            "confidence": 0.0,
        }

    confidence = sum(c["score"] for c in citations) / len(citations)

    confidence = max(0.0, min(1.0, confidence))

    return {
        "answer": raw,
        "citations": citations,
        "confidence": confidence,
    }
