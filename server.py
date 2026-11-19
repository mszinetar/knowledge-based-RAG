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
from google.genai.errors import APIError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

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


def is_overview_question(question: str) -> bool:
    q = question.lower().strip()
    return any(trigger in q for trigger in OVERVIEW_TRIGGERS)


def retrieve_graph_rag_context(question: str) -> tuple[list[str], str, str]:
    """Runs Vector Search + SPARQL Graph Search (or full catalog overview) and returns (doc_ids, graph_triples, full_prompt)."""
    if is_overview_question(question):
        # Fetch ALL documents from ChromaDB and ALL entity triples from the RDF graph
        all_records = collection.get(include=["documents"])
        retrieved_ids = all_records["ids"]
        retrieved_docs = all_records["documents"]

        overview_query = """
        PREFIX tech: <http://example.org/tech#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        SELECT ?entity ?property ?target
        WHERE {
            ?entity ?property ?target .
            FILTER(?property != tech:hasDocument && ?property != rdfs:subClassOf)
        }
        """
        graph_lines = []
        for row in graph.query(overview_query):
            s = row.entity.split("#")[-1]
            p = row.property.split("#")[-1]
            o = row.target.split("#")[-1] if "#" in str(row.target) else str(row.target)
            if o not in ("Class", "Property", "Technology"):
                triple = f"- {s} {p} {o}"
                if triple not in graph_lines:
                    graph_lines.append(triple)
    else:
        # Standard top-3 Vector Search + directional Graph Search
        results = collection.query(query_texts=[question], n_results=3)
        retrieved_docs = results["documents"][0]
        retrieved_ids = results["ids"][0]

        graph_lines = []
        for doc_id in retrieved_ids:
            # 1. Outgoing triples: entity -> property -> target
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

            # 2. Incoming triples: source -> property -> entity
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

    graph_context = "\n".join(graph_lines) if graph_lines else "- No direct graph triples found."
    context_text = "\n\n".join(retrieved_docs)

    prompt = f"""You are a senior software architect assistant for a specific tech-stack knowledge base.
Answer the user's question using ONLY the Knowledge Graph and Document details provided below.

STRICT RULES:
1. If the user asks what you know about or asks for an overview of your knowledge base, group all technologies from the Knowledge Graph by their ontology category (Languages, Runtimes, Frontend Libraries, Backend Frameworks, Databases, ORMs, Infrastructure) and include a concise 1-sentence summary of each technology using the Document details, along with how they connect.
2. If the user's question is unrelated to the technologies in the context (e.g., general trivia, creative writing, stories, dinner plans) OR cannot be answered from the provided context, you MUST refuse by saying: "I don't have information about that in my knowledge base."
3. Do NOT invent stories, analogies, or outside facts to force the context to fit an unrelated prompt.
4. Write your answer in clean, natural prose—do NOT quote raw RDF triple syntax (like "(Prisma usesLanguage TypeScript)") in your final response.

FROM THE KNOWLEDGE GRAPH (Strict logical constraints):
{graph_context}

DETAILS FROM THE DOCUMENTS (Text descriptions):
{context_text}

QUESTION:
{question}
"""
    return retrieved_ids, graph_context, prompt


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=5),
    retry=retry_if_exception_type(APIError),
)
async def stream_primary_llm(model_id: str, prompt: str):
    return await client.aio.models.generate_content_stream(
        model=model_id,
        contents=prompt,
    )


def extract_user_prompt(messages: list[dict]) -> str:
    """Extracts the latest user messagew text from AI SDK UIMessage format."""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            parts = msg.get("parts", [])
            text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
            if text:
                return text
            if isinstance(msg.get("content"), str):
                return msg["content"]
    return ""


async def stream_ai_sdk_response(question: str, model_id: str):
    msg_id = f"msg-{uuid.uuid4().hex}"
    reasoning_id = f"reasoning-{uuid.uuid4().hex}"
    text_id = f"text-{uuid.uuid4().hex}"

    # 1. Start stream & immediately open the spinning "Thinking" trace
    yield f"data: {json.dumps({'type': 'start', 'messageId': msg_id})}\n\n"
    yield f"data: {json.dumps({'type': 'reasoning-start', 'id': reasoning_id})}\n\n"
    await asyncio.sleep(1)
    yield f"data: {json.dumps({'type': 'reasoning-delta', 'id': reasoning_id, 'delta': 'Searching ChromaDB vectors & querying RDF graph...\n\n'})}\n\n"

    # 2. Run retrieval without blocking the event loop
    doc_ids, graph_context, full_prompt = await asyncio.to_thread(
        retrieve_graph_rag_context, question
    )

    trace_summary = (
        f"Matched ChromaDB documents: {', '.join(doc_ids)}\n\n"
        f"Extracted RDF Graph Triples:\n{graph_context}"
    )
    yield f"data: {json.dumps({'type': 'reasoning-delta', 'id': reasoning_id, 'delta': trace_summary})}\n\n"
    yield f"data: {json.dumps({'type': 'reasoning-end', 'id': reasoning_id})}\n\n"

    # 3. Stream LLM answer asynchronously (with Tenacity retry + fallback)
    yield f"data: {json.dumps({'type': 'text-start', 'id': text_id})}\n\n"

    primary_model = model_id or "gemini-3.1-flash-lite"
    try:
        response_stream = await stream_primary_llm(primary_model, full_prompt)
        async for chunk in response_stream:
            if chunk.text:
                yield f"data: {json.dumps({'type': 'text-delta', 'id': text_id, 'delta': chunk.text})}\n\n"
    except Exception:
        yield f"data: {json.dumps({'type': 'text-delta', 'id': text_id, 'delta': '*[Primary model busy — switching to fallback gemini-3.5-flash-lite]*\n\n'})}\n\n"
        try:
            fallback_stream = await client.aio.models.generate_content_stream(
                model="gemini-3.5-flash-lite",
                contents=full_prompt,
            )
            async for chunk in fallback_stream:
                if chunk.text:
                    yield f"data: {json.dumps({'type': 'text-delta', 'id': text_id, 'delta': chunk.text})}\n\n"
        except Exception as fallback_e:
            yield f"data: {json.dumps({'type': 'text-delta', 'id': text_id, 'delta': f'Critical Error: {fallback_e}'})}\n\n"

    yield f"data: {json.dumps({'type': 'text-end', 'id': text_id})}\n\n"
    yield f"data: {json.dumps({'type': 'finish'})}\n\n"
    yield "data: [DONE]\n\n"


@app.post("/api/chat")
async def chat(request: Request):
    body = await request.json()
    messages = body.get("messages", [])
    model_id = body.get("model", "gemini-3.1-flash-lite")
    question = extract_user_prompt(messages)

    return StreamingResponse(
        stream_ai_sdk_response(question, model_id),
        media_type="text/event-stream",
        headers={
            "x-vercel-ai-ui-message-stream": "v1",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


# Mount the compiled static frontend LAST so /api/chat takes priority
app.mount("/", StaticFiles(directory="frontend/out", html=True), name="static")