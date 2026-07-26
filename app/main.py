import uuid
from datetime import datetime
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Dict

from app.models import IncidentCreate, Incident, Problem, ChangeRequest
from app.database import (
    incidents_db,
    problems_db,
    changes_db,
    save_incident,
    save_problem,
    save_change_request,
    get_vector_store
)
from app.agent import process_incident_workflow, setup_semantic_kernel

app = FastAPI(
    title="Incident Management Agentic AI API",
    description="Automated Incident routing, RAG search, Problem Grouping, and Change drafting workflow.",
    version="1.0.0"
)

# Allow CORS for easy web testing
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    """Initializes external components (like Semantic Kernel) on startup."""
    print("Starting up FastAPI application...")
    try:
        # Pre-initialize Semantic Kernel to check configuration
        await setup_semantic_kernel()
    except Exception as e:
        print(f"Semantic Kernel startup notice: {e}")

@app.post("/api/incidents", response_model=Incident, status_code=201)
async def create_incident(payload: IncidentCreate):
    """
    Creates a new incident and triggers the agentic AI workflow.
    This analyzes the incident, performs RAG over history, predicts categories,
    links existing/new problems, and drafts change requests if needed.
    """
    try:
        incident_id = f"INC-{uuid.uuid4().hex[:6].upper()}"
        new_incident = Incident(
            id=incident_id,
            description=payload.description,
            environment=payload.environment,
            created_at=datetime.now()
        )
        
        # Save first to establish record
        save_incident(new_incident)
        
        # Execute agent workflow (RAG + LLM analysis + business rules)
        analyzed_incident = await process_incident_workflow(new_incident)
        return analyzed_incident
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process incident: {str(e)}")

@app.get("/api/incidents", response_model=List[Incident])
def get_all_incidents():
    """Fetches all incident records."""
    return list(incidents_db.values())

@app.get("/api/problems", response_model=List[Problem])
def get_all_problems():
    """Fetches all problem records."""
    return list(problems_db.values())

@app.get("/api/changes", response_model=List[ChangeRequest])
def get_all_changes():
    """Fetches all change requests."""
    return list(changes_db.values())

@app.post("/api/seed", status_code=200)
async def seed_data():
    """
    Seeds the in-memory database and ChromaDB vector store with historical incidents.
    This creates realistic test scenarios for the RAG search and auto-grouping.
    """
    try:
        # Clear existing keys first to ensure clean seed
        incidents_db.clear()
        problems_db.clear()
        changes_db.clear()
        
        # Reset ChromaDB collection if initialized
        try:
            vs = get_vector_store()
            # Delete existing collection documents
            all_ids = list(incidents_db.keys())
            if all_ids:
                vs.delete(ids=all_ids)
        except Exception:
            pass # ignore if vector store fails or is empty

        # Create Historical incident 1 (Resolved by change)
        inc1 = Incident(
            id="INC-H00001",
            description="Database connection pool exhausted in Production environment causing slow responses.",
            environment="Production",
            category="Database",
            priority="High",
            impact="High",
            assignment_group="DBA Team",
            status="Resolved",
            root_cause="Connection pool sizing too low (max_connections = 20) under peak traffic.",
            resolution_steps="Increased connection pool size in application configuration database.yml to 100 and updated postgres config.",
            linked_change_id="CHG-H001",
            created_at=datetime.now() - type(datetime.now().microsecond == 0)(days=10) # 10 days ago
        )
        
        # Create Historical incident 2 (Recurring instance 2)
        inc2 = Incident(
            id="INC-H00002",
            description="Database connection pool exhausted in Production environment causing slow responses.",
            environment="Production",
            category="Database",
            priority="High",
            impact="High",
            assignment_group="DBA Team",
            status="Resolved",
            root_cause="Connection pool sizing too low (max_connections = 20) under peak traffic.",
            resolution_steps="Increased connection pool size in application configuration database.yml to 100 and updated postgres config.",
            linked_change_id="CHG-H001",
            created_at=datetime.now() - type(datetime.now().microsecond == 0)(days=9) # 9 days ago
        )
        
        # Create Change Request for historical database fix
        chg1 = ChangeRequest(
            id="CHG-H001",
            description="Update database pool size configuration and apply postgres connections limit patch.",
            category="Database",
            status="Implemented",
            planned_start=datetime.now() - type(datetime.now().microsecond == 0)(days=9),
            planned_end=datetime.now() - type(datetime.now().microsecond == 0)(days=9, hours=-2),
            risk_level="Medium",
            priority="High",
            linked_incident_id="INC-H00001",
            created_at=datetime.now() - type(datetime.now().microsecond == 0)(days=10)
        )
        
        # Create unrelated Incident (UI issue)
        inc3 = Incident(
            id="INC-H00003",
            description="Users report main login portal page is showing blank screens on Safari browsers.",
            environment="Production",
            category="Software",
            priority="Medium",
            impact="Medium",
            assignment_group="Frontend Team",
            status="Resolved",
            root_cause="Safari does not support the ES2022 nullish coalescing syntax in web assets.",
            resolution_steps="Reconfigured babel compiler to target ES6 standard targets.",
            created_at=datetime.now() - type(datetime.now().microsecond == 0)(days=5)
        )
        
        # Save all to databases and index them in ChromaDB vector store
        save_incident(inc1)
        save_incident(inc2)
        save_incident(inc3)
        save_change_request(chg1)
        
        return {
            "status": "success",
            "message": "Database successfully seeded with 3 incidents and 1 change request.",
            "seeded_incidents": [inc1.id, inc2.id, inc3.id],
            "seeded_changes": [chg1.id]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Seeding failed: {str(e)}")
