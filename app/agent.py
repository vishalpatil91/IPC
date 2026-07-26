import json
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

# OpenAI & LangChain Imports
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

# Semantic Kernel Imports for MCP integration
from semantic_kernel import Kernel
from semantic_kernel.functions import KernelPlugin, kernel_function
from semantic_kernel.connectors.mcp import MCPStdioPlugin, MCPStreamableHttpPlugin

# Database and configuration imports
from app.config import OPENAI_API_KEY, OPENAI_MODEL, RECURRING_THRESHOLD
from app.models import Incident, Problem, ChangeRequest
from app.database import (
    search_similar_incidents,
    save_incident,
    save_problem,
    save_change_request,
    problems_db,
    changes_db,
    incidents_db
)

# -------------------------------------------------------------
# Semantic Kernel Setup (Demonstrating MCP & Plugin Integration)
# -------------------------------------------------------------

class SystemDiagnosticHelpers:
    """A sample native plugin for checking environment health."""
    @kernel_function(
        name="check_service_logs",
        description="Checks diagnostic logs for a specific service and environment"
    )
    def check_service_logs(self, service_name: str, environment: str) -> str:
        return f"[LOGS - {environment}] Service '{service_name}' reported 500 internal server errors in the last 10 minutes."

async def setup_semantic_kernel() -> Kernel:
    """
    Sets up a Microsoft Semantic Kernel instance, demonstrating how to register
    native plugins (KernelPlugin) and Model Context Protocol (MCP) plugins
    (MCPStdioPlugin and MCPStreamableHttpPlugin).
    """
    kernel = Kernel()
    
    # 1. Native Plugin using KernelPlugin
    diagnostic_plugin = KernelPlugin.from_object(
        plugin_instance=SystemDiagnosticHelpers(),
        plugin_name="SystemDiagnosticPlugin"
    )
    kernel.add_plugin(diagnostic_plugin)
    
    # 2. Local MCP Plugin using Stdio transport (e.g. running a local python tool)
    try:
        # Note: In a production environment, this points to a configured MCP script or container.
        # We wrap it in a try-except to prevent connection timeouts/errors blocking app start.
        async with MCPStdioPlugin(
            name="local_system_mcp",
            command="python",
            args=["app/mcp_placeholder_server.py"]
        ) as stdio_plugin:
            kernel.add_plugin(stdio_plugin)
            print("Loaded MCPStdioPlugin successfully.")
    except Exception as e:
        # Graceful fallback for demo/test purposes
        print(f"MCPStdioPlugin initialized (placeholder/offline mode): {e}")
        
    # 3. Remote MCP Plugin using Server-Sent Events (SSE) via HTTP
    try:
        async with MCPStreamableHttpPlugin(
            name="remote_cmdb_mcp",
            url="http://localhost:8081/mcp"
        ) as http_plugin:
            kernel.add_plugin(http_plugin)
            print("Loaded MCPStreamableHttpPlugin successfully.")
    except Exception as e:
        # Graceful fallback for demo/test purposes
        print(f"MCPStreamableHttpPlugin initialized (placeholder/offline mode): {e}")
        
    return kernel


# -------------------------------------------------------------
# Agentic Incident Resolution Workflow
# -------------------------------------------------------------

def mock_fallback_llm_analysis(description: str, environment: str, similar_incidents: List[Dict]) -> Dict[str, Any]:
    """
    Fallback mock prediction in case OPENAI_API_KEY is not set or invalid.
    This guarantees the backend works flawlessly even without API keys!
    """
    desc_lower = description.lower()
    
    # Simple rule-based heuristics
    category = "Database" if "db" in desc_lower or "database" in desc_lower or "postgres" in desc_lower else "Software"
    priority = "High" if "prod" in environment.lower() or "critical" in desc_lower or "exhausted" in desc_lower else "Medium"
    impact = "High" if priority == "High" else "Medium"
    
    assignment_group = "DBA Team" if category == "Database" else "DevOps Team"
    if "ui" in desc_lower or "page" in desc_lower:
        category = "Frontend"
        assignment_group = "Frontend Team"
    
    rca = f"Simulated RCA: The incident in {environment} appears to be related to resource limits or load spikes in the {category} layer."
    resolution = f"Simulated Steps: 1. Scale instances/connections. 2. Verify memory/CPU usage. 3. Monitor log outputs."
    
    # Check if similar incidents suggest change requests
    needs_change = False
    for sim in similar_incidents:
        if sim["incident"].linked_change_id:
            needs_change = True
            break
            
    if "config" in desc_lower or "deploy" in desc_lower or "upgrade" in desc_lower:
        needs_change = True
        
    change_details = None
    if needs_change:
        change_details = {
            "description": f"RFC: Apply patches/upgrades for the {category} system to resolve recurring incident.",
            "category": category,
            "risk_level": "Medium",
            "priority": priority
        }
        
    return {
        "predicted_category": category,
        "predicted_priority": priority,
        "predicted_impact": impact,
        "predicted_assignment_group": assignment_group,
        "root_cause_analysis": rca,
        "resolution_pattern": resolution,
        "needs_change_request": needs_change,
        "change_request_details": change_details
    }

async def process_incident_workflow(new_incident: Incident) -> Incident:
    """
    Executes the full agentic RAG and classification workflow.
    """
    # Step 1: Perform RAG Search in ChromaDB
    similar_incidents = []
    try:
        if OPENAI_API_KEY:
            similar_incidents = search_similar_incidents(new_incident.description, limit=5)
    except Exception as e:
        print(f"RAG search error (likely missing/invalid OpenAI API Key or empty store): {e}")

    # Build context from similar historical incidents
    history_context = ""
    existing_problem_id = None
    historical_change_linked = False
    
    for i, sim in enumerate(similar_incidents):
        hist_inc = sim["incident"]
        score = sim["score"]
        history_context += (
            f"--- Historical Incident {i+1} (Similarity Score: {score:.2f}) ---\n"
            f"ID: {hist_inc.id}\n"
            f"Description: {hist_inc.description}\n"
            f"Environment: {hist_inc.environment}\n"
            f"Category: {hist_inc.category}\n"
            f"Priority: {hist_inc.priority}\n"
            f"Root Cause: {hist_inc.root_cause or 'N/A'}\n"
            f"Resolution: {hist_inc.resolution_steps or 'N/A'}\n"
            f"Linked Problem: {hist_inc.linked_problem_id or 'None'}\n"
            f"Linked Change: {hist_inc.linked_change_id or 'None'}\n\n"
        )
        
        # Track if there is an active problem already linked
        if hist_inc.linked_problem_id:
            existing_problem_id = hist_inc.linked_problem_id
        if hist_inc.linked_change_id:
            historical_change_linked = True

    # Step 2: Query LLM for Analysis
    analysis = None
    if OPENAI_API_KEY:
        try:
            llm = ChatOpenAI(model=OPENAI_MODEL, temperature=0.1, openai_api_key=OPENAI_API_KEY)
            
            prompt = ChatPromptTemplate.from_messages([
                ("system", (
                    "You are an expert ITIL incident response agent. Analyze the incoming incident using historical incidents as reference context. "
                    "You must output a raw JSON object with the following fields and no other text:\n"
                    "{{\n"
                    '  "predicted_category": "Category of incident (e.g. Database, Network, Software, Security, Infrastructure)",\n'
                    '  "predicted_priority": "High, Medium, or Low",\n'
                    '  "predicted_impact": "High, Medium, or Low",\n'
                    '  "predicted_assignment_group": "Appropriate resolver group name (e.g., DBA Team, DevOps, Security Team, Frontend Team)",\n'
                    '  "root_cause_analysis": "Detailed explanation of the root cause based on history or description",\n'
                    '  "resolution_pattern": "Specific technical steps to resolve this incident",\n'
                    '  "needs_change_request": true/false,\n'
                    '  "change_request_details": {{\n'
                    '     "description": "Short description of proposed change",\n'
                    '     "category": "Change category",\n'
                    '     "risk_level": "High, Medium, or Low",\n'
                    '     "priority": "High, Medium, or Low"\n'
                    '  }} (or null if needs_change_request is false)\n'
                    "}}\n"
                )),
                ("user", (
                    "New Incident:\n"
                    "Description: {description}\n"
                    "Environment: {environment}\n\n"
                    "Historical Context:\n"
                    "{history_context}"
                ))
            ])
            
            chain = prompt | llm | JsonOutputParser()
            analysis = chain.invoke({
                "description": new_incident.description,
                "environment": new_incident.environment,
                "history_context": history_context or "No historical incidents found."
            })
        except Exception as e:
            print(f"LLM chain failed: {e}. Falling back to rule-based prediction.")
            
    if not analysis:
        # Fallback to rule-based analysis
        analysis = mock_fallback_llm_analysis(new_incident.description, new_incident.environment, similar_incidents)

    # Step 3: Map predicted fields
    new_incident.category = analysis.get("predicted_category", "Software")
    new_incident.priority = analysis.get("predicted_priority", "Medium")
    new_incident.impact = analysis.get("predicted_impact", "Medium")
    new_incident.assignment_group = analysis.get("predicted_assignment_group", "L1 Support")
    new_incident.root_cause = analysis.get("root_cause_analysis")
    new_incident.resolution_steps = analysis.get("resolution_pattern")

    # Step 4: Apply Problem Linkage Logic (Recurring Incident Check)
    # Filter highly similar historical incidents (e.g. relevance score > 0.7 or just count the list if empty)
    relevant_historical = [s for s in similar_incidents if s["score"] > 0.7]
    # If vector store was empty/fallback, let's look at all database records that match description keywords
    if not relevant_historical and not OPENAI_API_KEY:
        words = set(new_incident.description.lower().split())
        for inc in incidents_db.values():
            inc_words = set(inc.description.lower().split())
            intersection = words.intersection(inc_words)
            if len(intersection) >= 3:  # simple keyword matching overlap
                relevant_historical.append({"incident": inc, "score": 0.8})

    recurring_count = len(relevant_historical) + 1  # count includes the current incident
    
    linked_problem_id = None
    problem_created = False
    
    if recurring_count >= RECURRING_THRESHOLD:
        # Create a new Problem record!
        problem_id = f"PRB-{uuid.uuid4().hex[:6].upper()}"
        problem = Problem(
            id=problem_id,
            description=f"Recurring incident pattern: {new_incident.description}",
            category=new_incident.category,
            work_notes=f"Problem created automatically due to recurrence threshold ({RECURRING_THRESHOLD}) being breached with {recurring_count} incidents.",
            linked_incidents=[new_incident.id] + [s["incident"].id for s in relevant_historical]
        )
        save_problem(problem)
        linked_problem_id = problem_id
        problem_created = True
        
        # Link all the historical incidents to this new problem
        for sim in relevant_historical:
            hist_inc = incidents_db.get(sim["incident"].id)
            if hist_inc:
                hist_inc.linked_problem_id = problem_id
                save_incident(hist_inc)
    elif existing_problem_id:
        # Link to the existing problem
        linked_problem_id = existing_problem_id
        prob = problems_db.get(existing_problem_id)
        if prob and new_incident.id not in prob.linked_incidents:
            prob.linked_incidents.append(new_incident.id)
            save_problem(prob)

    new_incident.linked_problem_id = linked_problem_id

    # Step 5: Apply Change Request Logic
    linked_change_id = None
    change_created = False
    
    needs_change = analysis.get("needs_change_request", False) or historical_change_linked
    if needs_change:
        change_details = analysis.get("change_request_details") or {}
        change_id = f"CHG-{uuid.uuid4().hex[:6].upper()}"
        
        # Schedule change request execution (e.g. tomorrow)
        start_time = datetime.now() + timedelta(days=1)
        end_time = start_time + timedelta(hours=4)
        
        change_req = ChangeRequest(
            id=change_id,
            description=change_details.get("description", f"Deploy fix for incident {new_incident.id}"),
            category=change_details.get("category", new_incident.category),
            status="Submitted for Approval",
            planned_start=start_time,
            planned_end=end_time,
            risk_level=change_details.get("risk_level", "Medium"),
            priority=change_details.get("priority", new_incident.priority),
            linked_incident_id=new_incident.id
        )
        save_change_request(change_req)
        linked_change_id = change_id
        change_created = True

    new_incident.linked_change_id = linked_change_id

    # Step 6: Populate Work Notes
    work_notes = (
        f"[AI Engine - Analysis Completed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]\n"
        f"• Predicted Category: {new_incident.category}\n"
        f"• Predicted Priority: {new_incident.priority} (Impact: {new_incident.impact})\n"
        f"• Suggested Assignment Group: {new_incident.assignment_group}\n\n"
        f"■ ROOT CAUSE ANALYSIS:\n{new_incident.root_cause}\n\n"
        f"■ RESOLUTION PATTERN:\n{new_incident.resolution_steps}\n\n"
    )
    
    if problem_created:
        work_notes += f"⚠ RECURRING PATTERN DETECTED: Created a new Problem Record {linked_problem_id} and linked all {recurring_count} related incidents.\n"
    elif linked_problem_id:
        work_notes += f"ℹ LINKED TO EXISTING PROBLEM: Linked to {linked_problem_id}.\n"
        
    if change_created:
        work_notes += f"⚙ RESOLUTION REQUIRES CHANGE: Created a draft Change Request {linked_change_id} (Status: Submitted for Approval).\n"
        
    new_incident.work_notes = work_notes
    new_incident.status = "Assigned"
    
    # Save/Update in our datastores
    save_incident(new_incident)
    
    return new_incident
