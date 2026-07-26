import uuid
from typing import Dict, List, Optional
from datetime import datetime
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings
from app.models import Incident, Problem, ChangeRequest
from app.config import CHROMA_PERSIST_DIRECTORY, OPENAI_API_KEY

# In-memory database for quick storage and CRUD operations
incidents_db: Dict[str, Incident] = {}
problems_db: Dict[str, Problem] = {}
changes_db: Dict[str, ChangeRequest] = {}

# ChromaDB vector store for RAG
_vector_store: Optional[Chroma] = None

def get_vector_store() -> Chroma:
    global _vector_store
    if _vector_store is None:
        # Initialize Langchain OpenAI Embeddings
        embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY)
        # Use Chroma from langchain_chroma
        _vector_store = Chroma(
            collection_name="historical_incidents",
            embedding_function=embeddings,
            persist_directory=CHROMA_PERSIST_DIRECTORY
        )
    return _vector_store

def save_incident(incident: Incident):
    incidents_db[incident.id] = incident
    # Index in vector store for semantic retrieval
    vector_store = get_vector_store()
    
    # We combine description, category, and resolution steps for richer RAG context
    doc_content = (
        f"Incident ID: {incident.id}\n"
        f"Description: {incident.description}\n"
        f"Environment: {incident.environment}\n"
        f"Category: {incident.category or 'Unknown'}\n"
        f"Priority: {incident.priority or 'Unknown'}\n"
        f"Impact: {incident.impact or 'Unknown'}\n"
        f"Assignment Group: {incident.assignment_group or 'Unknown'}\n"
        f"Root Cause: {incident.root_cause or 'N/A'}\n"
        f"Resolution: {incident.resolution_steps or 'N/A'}\n"
        f"Resolved by Change: {'Yes' if incident.linked_change_id else 'No'}\n"
    )
    
    # Add or update in Chroma
    # Using the incident ID as the document ID
    vector_store.add_texts(
        texts=[doc_content],
        metadatas=[{
            "id": incident.id,
            "environment": incident.environment,
            "category": incident.category or "",
            "priority": incident.priority or "",
            "linked_change_id": incident.linked_change_id or "",
            "linked_problem_id": incident.linked_problem_id or ""
        }],
        ids=[incident.id]
    )

def search_similar_incidents(description: str, limit: int = 5) -> List[Dict]:
    vector_store = get_vector_store()
    # Perform similarity search with score
    results = vector_store.similarity_search_with_relevance_scores(description, k=limit)
    
    similar_incidents = []
    for doc, score in results:
        inc_id = doc.metadata.get("id")
        # Fetch actual state from DB if available, else use doc content
        incident_obj = incidents_db.get(inc_id)
        if incident_obj:
            similar_incidents.append({
                "incident": incident_obj,
                "score": float(score),
                "text": doc.page_content
            })
        else:
            # Reconstruct from text metadata
            similar_incidents.append({
                "incident": Incident(
                    id=inc_id,
                    description=doc.page_content.split("\nDescription: ")[1].split("\nEnvironment: ")[0] if "\nDescription: " in doc.page_content else "Unknown",
                    environment=doc.metadata.get("environment", ""),
                    category=doc.metadata.get("category"),
                    priority=doc.metadata.get("priority"),
                    linked_change_id=doc.metadata.get("linked_change_id"),
                    linked_problem_id=doc.metadata.get("linked_problem_id")
                ),
                "score": float(score),
                "text": doc.page_content
            })
    return similar_incidents

def save_problem(problem: Problem):
    problems_db[problem.id] = problem

def save_change_request(change: ChangeRequest):
    changes_db[change.id] = change

def get_incident(incident_id: str) -> Optional[Incident]:
    return incidents_db.get(incident_id)

def get_problem(problem_id: str) -> Optional[Problem]:
    return problems_db.get(problem_id)

def get_change_request(change_id: str) -> Optional[ChangeRequest]:
    return changes_db.get(change_id)
