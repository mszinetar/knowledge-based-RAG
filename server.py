import asyncio
import json
import os
import uuid
import chromadb
import rdflib
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from google import genai

load_dotenv()

app = FastAPI()

# 1. Gemini Client
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
client = genai.Client(api_key=GEMINI_API_KEY)

# 2. Connect to ChromaDB (Vector Database)
db_path = os.path.join(os.getcwd(), "chroma_db")
chroma_client = chromadb.PersistentClient(path=db_path)
collection = chroma_client.get_collection(name="tech_stack")

# 3. Load the RDF Knowledge Graph
graph = rdflib.Graph()
graph.parse("graph/tech_ontology.ttl", format="turtle")

OVERVIEW_TRIGGERS = (
    "what do you know",
    "what is in your knowledge",
    "what's in your knowledge",
    "what technologies",
    "list all",
    "summarize your knowledge",
    "what can you help",
    "what can i ask",
)

ONTOLOGY_SKIP_TYPES = {
    "Class",
    "Property",
    "Technology",
    "ORM",
    "Database",
    "BackendFramework",
    "FrontendLibrary",
    "Language",
    "Runtime",
    "Infrastructure",
}


def is_overview_question(question: str) -> bool:
    q = question.lower().strip()
    return any(trigger in q for trigger in OVERVIEW_TRIGGERS)


def retrieve_graph_rag_context(
    question: str, use_graph: bool = True
) -> tuple[list[str], str, str]:
    """Runs Vector Search + optional 1-hop & 2-hop SPARQL Graph Search."""
    graph_lines = []

    if is_overview_question(question):
        all_records = collection.get(include=["documents"])
        retrieved_ids = all_records["ids"]
        retrieved_docs = all_records["documents"]

        if use_graph:
            overview_query = """
            PREFIX tech: <http://example.org/tech#>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT ?entity ?property ?target
            WHERE {
                ?entity ?property ?target .
                FILTER(?property != tech:hasDocument && ?property != rdfs:subClassOf)
            }
            """
            for row in graph.query(overview_query):
                s = row.entity.split("#")[-1]
                p = row.property.split("#")[-1]
                o = row.target.split("#")[-1] if "#" in str(row.target) else str(row.target)
                if o not in ("Class", "Property", "Technology"):
                    triple = f"- {s} {p} {o}"
                    if triple not in graph_lines:
                        graph_lines.append(triple)
    else:
        results = collection.query(query_texts=[question], n_results=3)
        retrieved_docs = results["documents"][0]
        retrieved_ids = results["ids"][0]

        if use_graph:
            for doc_id in retrieved_ids:
                # 1. Outgoing 1-hop triples: entity -> property -> target
                outgoing_query = f"""
                PREFIX tech: <http://example.org/tech#>
                SELECT ?entity ?property ?target
                WHERE {{
                    ?entity tech:hasDocument "{doc_id}" .
                    ?entity ?property ?target .
                }}
                """
                for row in graph.query(outgoing_query):
                    s = row.entity.split("#")[-1]
                    p = row.property.split("#")[-1]
                    o = row.target.split("#")[-1] if "#" in str(row.target) else str(row.target)
                    if p != "hasDocument":
                        triple = f"- {s} {p} {o}"
                        if triple not in graph_lines:
                            graph_lines.append(triple)

                # 2. Incoming 1-hop triples: source -> property -> entity
                incoming_query = f"""
                PREFIX tech: <http://example.org/tech#>
                SELECT ?source ?property ?entity
                WHERE {{
                    ?entity tech:hasDocument "{doc_id}" .
                    ?source ?property ?entity .
                }}
                """
                for row in graph.query(incoming_query):
                    s = row.source.split("#")[-1]
                    p = row.property.split("#")[-1]
                    o = row.entity.split("#")[-1]
                    triple = f"- {s} {p} {o}"
                    if triple not in graph_lines:
                        graph_lines.append(triple)

                # 3. 2-hop triples via shared intermediate nodes (e.g. SQLAlchemy -> Python <- FastAPI)
                two_hop_query = f"""
                PREFIX tech: <http://example.org/tech#>
                PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
                SELECT ?mid ?p2 ?neighbor
                WHERE {{
                    ?entity tech:hasDocument "{doc_id}" .
                    ?entity ?p1 ?mid .
                    ?neighbor ?p2 ?mid .
                    FILTER(
                        ?neighbor != ?entity &&
                        ?p1 != tech:hasDocument &&
                        ?p2 != tech:hasDocument &&
                        ?p1 != rdfs:subClassOf &&
                        ?p2 != rdfs:subClassOf
                    )
                }}
                """
                for row in graph.query(two_hop_query):
                    s = row.neighbor.split("#")[-1]
                    p = row.p2.split("#")[-1]
                    o = row.mid.split("#")[-1] if "#" in str(row.mid) else str(row.mid)
                    if o not in ONTOLOGY_SKIP_TYPES:
                        triple = f"- {s} {p} {o}"
                        if triple not in graph_lines:
                            graph_lines.append(triple)

    context_text = "\n\n".join(retrieved_docs)

    if use_graph:
        graph_context = "\n".join(graph_lines) if graph_lines else "- No direct graph triples found."
        graph_section = f"FROM THE KNOWLEDGE GRAPH (Strict logical constraints):\n{graph_context}\n\n"
        source_label = "the Knowledge Graph and Document details"
    else:
        graph_context = "Disabled (ChromaDB vector-only mode)"
        graph_section = ""
        source_label = "the Document details"

    prompt = f"""You are a senior software architect assistant for a specific tech-stack knowledge base.
Answer the user's question using ONLY {source_label} provided below.

STRICT RULES:
1. If the user asks what you know about or asks for an overview of your knowledge base, group all technologies by category (Languages, Runtimes, Frontend Libraries, Backend Frameworks, Databases, ORMs, Infrastructure) and include a concise 1-sentence summary of each technology using the Document details, along with how they connect.
2. If the user's question is unrelated to the technologies in the context (e.g., general trivia, creative writing, stories, dinner plans) OR cannot be answered from the provided context, you MUST refuse by saying: "I don't have information about that in my knowledge base."
3. Do NOT invent stories, analogies, or outside facts to force the context to fit an unrelated prompt.
4. Write your answer in clean, natural prose—do NOT quote raw RDF triple syntax (like "(Prisma usesLanguage TypeScript)") in your final response.

{graph_section}DETAILS FROM THE DOCUMENTS (Text descriptions):
{context_text}

QUESTION:
{question}
"""
    return retrieved_ids, graph_context, prompt


def extract_user_prompt(messages: list[dict]) -> str:
    """Extracts the latest user message text from AI SDK UIMessage format."""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            parts = msg.get("parts", [])
            text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
            if text:
                return text
            if isinstance(msg.get("content"), str):
                return msg["content"]
    return ""


async def stream_ai_sdk_response(question: str, model_id: str, use_graph: bool = True):
    msg_id = f"msg-{uuid.uuid4().hex}"
    reasoning_id = f"reasoning-{uuid.uuid4().hex}"
    text_id = f"text-{uuid.uuid4().hex}"
    actual_model: str | None = model_id
    used_fallback = False

    # 1. Start stream & immediately open the spinning "Thinking" trace
    search_msg = (
        "Searching ChromaDB vectors & querying RDF graph...\n\n"
        if use_graph
        else "Searching ChromaDB vectors only (Knowledge Graph disabled)...\n\n"
    )
    yield f"data: {json.dumps({'type': 'start', 'messageId': msg_id})}\n\n"
    yield f"data: {json.dumps({'type': 'reasoning-start', 'id': reasoning_id})}\n\n"
    yield f"data: {json.dumps({'type': 'reasoning-delta', 'id': reasoning_id, 'delta': search_msg})}\n\n"

    # 2. Run retrieval without blocking the event loop
    doc_ids, graph_context, full_prompt = await asyncio.to_thread(
        retrieve_graph_rag_context, question, use_graph
    )

    if use_graph:
        trace_summary = (
            f"Matched ChromaDB documents: {', '.join(doc_ids)}\n\n"
            f"Extracted RDF Graph Triples:\n{graph_context}\n\n"
            f"Synthesizing architectural response..."
        )
    else:
        trace_summary = (
            f"Matched ChromaDB documents: {', '.join(doc_ids)}\n\n"
            f"RDF Knowledge Graph: Disabled\n\n"
            f"Synthesizing architectural response..."
        )
    yield f"data: {json.dumps({'type': 'reasoning-delta', 'id': reasoning_id, 'delta': trace_summary})}\n\n"

    # 3. Keep "Thinking" spinning until the first text token arrives from Gemini
    reasoning_closed = False

    def close_reasoning_and_start_text() -> str:
        return (
            f"data: {json.dumps({'type': 'reasoning-end', 'id': reasoning_id})}\n\n"
            f"data: {json.dumps({'type': 'text-start', 'id': text_id})}\n\n"
        )

    fallback_models = [
        m
        for m in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite")
        if m != model_id
    ]

    try:
        response_stream = await client.aio.models.generate_content_stream(
            model=model_id,
            contents=full_prompt,
        )
        async for chunk in response_stream:
            if chunk.text:
                if not reasoning_closed:
                    yield close_reasoning_and_start_text()
                    reasoning_closed = True
                yield f"data: {json.dumps({'type': 'text-delta', 'id': text_id, 'delta': chunk.text})}\n\n"
    except Exception as primary_e:
        print(f"[Primary model {model_id} failed]: {primary_e}")
        succeeded = False

        for fb_model in fallback_models:
            if not reasoning_closed:
                yield f"data: {json.dumps({'type': 'reasoning-delta', 'id': reasoning_id, 'delta': f'\n\nPrimary model busy — trying {fb_model}...'})}\n\n"
            try:
                actual_model = fb_model
                used_fallback = True
                fallback_stream = await client.aio.models.generate_content_stream(
                    model=fb_model,
                    contents=full_prompt,
                )
                async for chunk in fallback_stream:
                    if chunk.text:
                        if not reasoning_closed:
                            yield close_reasoning_and_start_text()
                            reasoning_closed = True
                        yield f"data: {json.dumps({'type': 'text-delta', 'id': text_id, 'delta': chunk.text})}\n\n"
                succeeded = True
                break
            except Exception as fallback_e:
                print(f"[Fallback model {fb_model} failed]: {fallback_e}")

        if not succeeded:
            actual_model = None
            used_fallback = False
            if not reasoning_closed:
                yield close_reasoning_and_start_text()
                reasoning_closed = True
            yield f"data: {json.dumps({'type': 'text-delta', 'id': text_id, 'delta': 'Couldn\'t generate an answer.'})}\n\n"

    if not reasoning_closed:
        yield close_reasoning_and_start_text()

    yield f"data: {json.dumps({'type': 'text-end', 'id': text_id})}\n\n"
    yield f"data: {json.dumps({'type': 'finish', 'messageMetadata': {'model': actual_model, 'useGraph': use_graph, 'usedFallback': used_fallback}})}\n\n"
    yield "data: [DONE]\n\n"


@app.post("/api/chat")
async def chat(request: Request):
    body = await request.json()
    messages = body.get("messages", [])
    model_id = body.get("model") or "gemini-3.5-flash-lite"
    use_graph = body.get("useGraph", True)
    question = extract_user_prompt(messages)

    return StreamingResponse(
        stream_ai_sdk_response(question, model_id, use_graph),
        media_type="text/event-stream",
        headers={
            "x-vercel-ai-ui-message-stream": "v1",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


app.mount("/", StaticFiles(directory="frontend/out", html=True), name="static")