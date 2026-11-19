import os
import chromadb
import rdflib
from google import genai
from google.genai.errors import APIError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from dotenv import load_dotenv

# 1. api key
load_dotenv()
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

# 2. Connect to ChromaDB (Vector Database)
db_path = os.path.join(os.getcwd(), "chroma_db")
chroma_client = chromadb.PersistentClient(path=db_path)
collection = chroma_client.get_collection(name="tech_stack")

# 3. Load the RDF Knowledge Graph
graph = rdflib.Graph()
graph.parse("graph/tech_ontology.ttl", format="turtle")

# Visual feedback for retries in the terminal
def print_retry(retry_state):
    print(f"  [Delay] Primary server is busy (503). Retrying attempt {retry_state.attempt_number}/3...")

# 1. RETRY LOGIC: Attempt the primary model up to 3 times
@retry(
    stop=stop_after_attempt(3), # Stop after 3 attempts to avoid spamming the server
    wait=wait_exponential(multiplier=1, min=2, max=5),
    retry=retry_if_exception_type(APIError),
    before_sleep=print_retry
)
def call_primary_llm(prompt):
    return client.models.generate_content(
        model='gemini-3.1-flash-lite',
        contents=prompt
    )

def ask_graph_rag(question):
    print(f"Question: '{question}'")
    print("Gathering context (Vectors + Graph)...")

    # A) Vector Search: Retrieve the top 3 most relevant text files
    results = collection.query(query_texts=[question], n_results=3)
    retrieved_docs = results['documents'][0]
    retrieved_ids = results['ids'][0]  

    # B) Graph Search: Query the logical facts associated with the retrieved files
    graph_context = ""
    for doc_id in retrieved_ids:
        # SPARQL query: "Find the entity linked to this document, and retrieve all its connections"
        query = f"""
        PREFIX tech: <http://example.org/tech#>
        SELECT ?subject ?property ?object
        WHERE {{
            ?subject tech:hasDocument "{doc_id}" .
            {{ ?subject ?property ?object . }} UNION {{ ?object ?property ?subject . }}
        }}
        """
        for row in graph.query(query):
            # Format triples (e.g., tech:React tech:usesLanguage tech:JavaScript)
            s = row.subject.split('#')[-1]
            p = row.property.split('#')[-1]
            o = row.object.split('#')[-1] if '#' in str(row.object) else str(row.object)
            graph_context += f"- {s} {p} {o}\n"

    # C) Compose RAG prompt
    print("Generating answer via the LLM...\n")
    context_text = "\n\n".join(retrieved_docs)
    
    prompt = f"""
    You are a senior software architect. 
    Answer the user's question based ONLY on the context provided.

    FROM THE KNOWLEDGE GRAPH (Strict logical constraints):
    {graph_context}

    DETAILS FROM THE DOCUMENTS (Text descriptions):
    {context_text}

    QUESTION:
    {question}
    """

    # 2. COMBINED CALL (Retry + Fallback)
    try:
        # Attempt to call the primary model with Tenacity retry logic
        response = call_primary_llm(prompt)
        return response.text
    
    except Exception as e:
        # If Tenacity fails after 3 attempts, trigger the FALLBACK
        print(f"\n  [Critical Info] The primary model is consistently unavailable. Switching to the fallback 'gemini-3.5-flash-lite' model...")
        try:
            # Single fallback attempt using a less burdened, older model
            fallback_response = client.models.generate_content(
                model='gemini-3.5-flash-lite',
                contents=prompt
            )
            return fallback_response.text
        except Exception as fallback_e:
            return f"Critical Error: No models are currently available via the API. Details: {fallback_e}"

# --- Test --- What ORM and database should I use for a framework that is based on React?
if __name__ == "__main__":
    test_q = "What should i use for a python api?"
    
    answer = ask_graph_rag(test_q)
    
    print("The LLM generated the following answer:")
    print("-" * 50)
    print(answer)
    print("-" * 50)