
import os
import chromadb

# 1. Initialize the ChromaDB client
# Creates a folder named "chroma_db" in the project root, where the vectors are stored persistently.
db_path = os.path.join(os.getcwd(), "chroma_db")
client = chromadb.PersistentClient(path=db_path)

# 2. Create a vector collection
# Creates the collection if it doesn't exist; otherwise, retrieves the existing one.
# An embedding model is automatically loaded in the background.
collection = client.get_or_create_collection(name="tech_stack")

# 3. Read documents from the docs/ folder
docs_dir = os.path.join(os.getcwd(), "docs")
documents = []
metadatas = []
ids = []

print("Reading and vectorizing documents...")

for filename in os.listdir(docs_dir):
    if filename.endswith(".txt"):
        file_path = os.path.join(docs_dir, filename)
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            
            documents.append(content)
            metadatas.append({"source": filename})
            ids.append(filename) 

# 4. Load data into the vector database
collection.upsert(
    documents=documents,
    metadatas=metadatas,
    ids=ids
)
print(f"Successfully loaded {len(documents)} documents into the database\n")

# 5. TEST SEARCH
# Let's try out semantic (meaning-based) search!
test_query = "What ORM should I use to connect a Node backend to a relational database?"
print(f"🔍 Question: '{test_query}'\n")

# ChromaDB automatically converts the query into a vector and finds the closest matching documents
results = collection.query(
    query_texts=[test_query],
    n_results=2  # Request the 2 most relevant documents
)

# Print the formatted results
print("🏆 Top results:")
for i in range(len(results['ids'][0])):
    doc_id = results['ids'][0][i]
    distance = results['distances'][0][i]  # Smaller number = greater similarity / shorter distance
    text = results['documents'][0][i]
    
    print(f"\n--- Result #{i+1} (File: {doc_id} | Distance: {distance:.4f}) ---")
    print(text[:250] + "...")
