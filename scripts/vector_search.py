
import os
import chromadb

db_path = os.path.join(os.getcwd(), "chroma_db")
client = chromadb.PersistentClient(path=db_path)

collection = client.get_or_create_collection(name="tech_stack")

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

collection.upsert(
    documents=documents,
    metadatas=metadatas,
    ids=ids
)
print(f"Successfully loaded {len(documents)} documents into the database\n")