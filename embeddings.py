import os
from sentence_transformers import SentenceTransformer
import chromadb

# We use a global variable to avoid reloading the model too often in backend
_model = None
_client = None

def get_embedding_model():
    global _model
    if _model is None:
        _model = SentenceTransformer('all-MiniLM-L6-v2')
    return _model

def get_chroma_client():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path="./chroma_data")
    return _client

def get_collection():
    client = get_chroma_client()
    return client.get_or_create_collection(
        name="tickets",
        metadata={"hnsw:space": "cosine"}
    )

def get_embedding(text: str):
    model = get_embedding_model()
    # Ensure it returns a list of floats
    return model.encode(text).tolist()
