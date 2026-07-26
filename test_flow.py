import os
import json
from fastapi.testclient import TestClient
from app.main import app

def run_integration_tests():
    client = TestClient(app)
    
    print("======================================================================")
    print("RUNNING AGENTIC INCIDENT MANAGEMENT WORKFLOW INTEGRATION TESTS")
    print("======================================================================\n")

    # Step 1: Seed the database
    print("[TEST 1] Seeding the database and vector store...")
    seed_response = client.post("/api/seed")
    assert seed_response.status_code == 200, "Seeding failed"
    seed_data = seed_response.json()
    print(f"✓ Success: {seed_data['message']}")
    print(f"  Seeded Incidents: {seed_data['seeded_incidents']}")
    print(f"  Seeded Change Requests: {seed_data['seeded_changes']}\n")

    # Check seeded incidents
    incidents_list = client.get("/api/incidents").json()
    print(f"  Current DB Incidents Count: {len(incidents_list)}")
    print("----------------------------------------------------------------------")

    # Step 2: Submit a new recurring incident
    print("[TEST 2] Submitting a new Incident (Database connection limit)...")
    new_inc_payload = {
        "description": "Database connection pool exhausted in Production environment causing slow responses.",
        "environment": "Production"
    }
    
    response = client.post("/api/incidents", json=new_inc_payload)
    assert response.status_code == 201, "Incident creation failed"
    result = response.json()
    
    print("\n=== AGENT ANALYSIS RESULT ===")
    print(f"Incident ID: {result['id']}")
    print(f"Status:      {result['status']}")
    print(f"Category:    {result['category']}")
    print(f"Priority:    {result['priority']}")
    print(f"Impact:      {result['impact']}")
    print(f"Group:       {result['assignment_group']}")
    print(f"Root Cause:  {result['root_cause']}")
    print(f"Resolution:  {result['resolution_steps']}")
    print(f"Linked PRB:  {result['linked_problem_id']}")
    print(f"Linked CHG:  {result['linked_change_id']}")
    print("\n--- Work Notes ---")
    print(result["work_notes"])
    print("=============================\n")

    # Step 3: Verify Problem linking (threshold breach grouping)
    print("[TEST 3] Verifying Problem record details...")
    problems_response = client.get("/api/problems")
    problems = problems_response.json()
    print(f"  Total Problems in DB: {len(problems)}")
    if problems:
        problem = problems[0]
        print(f"  PRB ID:          {problem['id']}")
        print(f"  PRB Description: {problem['description']}")
        print(f"  Linked Incidents (Expect 3): {problem['linked_incidents']}")
        assert len(problem['linked_incidents']) == 3, f"Expected 3 incidents linked, got {len(problem['linked_incidents'])}"
        print("  ✓ Recurring incident grouping working correctly!")
    print("----------------------------------------------------------------------")

    # Step 4: Verify Change Request drafting
    print("[TEST 4] Verifying Change Request creation...")
    changes_response = client.get("/api/changes")
    changes = changes_response.json()
    print(f"  Total Changes in DB: {len(changes)}")
    # Seeding creates 1 change. The new incident workflow should draft a new change, resulting in 2.
    assert len(changes) >= 2, f"Expected at least 2 change requests, got {len(changes)}"
    
    # Find the newly drafted change request linked to our incident
    new_change = next((c for c in changes if c['linked_incident_id'] == result['id']), None)
    assert new_change is not None, "Draft change request not linked to new incident"
    
    print(f"  CHG ID:          {new_change['id']}")
    print(f"  CHG Description: {new_change['description']}")
    print(f"  CHG Status:      {new_change['status']} (Expect: Submitted for Approval)")
    print(f"  Linked IncID:    {new_change['linked_incident_id']}")
    print("  ✓ Auto-change drafting working correctly!")
    print("----------------------------------------------------------------------")

    # Step 5: Transition incident to In Progress and suggest KB article
    print("[TEST 5] Transitioning Incident to 'In Progress' to check KB suggestions...")
    inprogress_response = client.put(f"/api/incidents/{result['id']}/inprogress")
    assert inprogress_response.status_code == 200, "Transition to In Progress failed"
    inprogress_result = inprogress_response.json()
    
    print(f"  Incident Status:      {inprogress_result['status']}")
    print(f"  Suggested KB Link:    {inprogress_result['suggested_kb_id']} (Expect: KB-H00001)")
    assert inprogress_result['suggested_kb_id'] == "KB-H00001", "Expected KB-H00001 to be suggested"
    print("  ✓ KB article lookup and suggestion working correctly!")
    print("----------------------------------------------------------------------")

    # Step 6: Create new distinct incident and resolve it to trigger KB generation
    print("[TEST 6] Creating and resolving a new distinct incident to trigger auto-KB generation...")
    redis_incident_payload = {
        "description": "Redis memory limits breached in Production environment causing caching layer outages.",
        "environment": "Production"
    }
    # Create the incident
    redis_inc_resp = client.post("/api/incidents", json=redis_incident_payload)
    assert redis_inc_resp.status_code == 201
    redis_inc = redis_inc_resp.json()
    
    # Resolve the incident with resolution steps
    resolve_payload = {
        "resolution_steps": "Increased redis maxmemory limit to 4gb and configured volatile-lru eviction policy in redis.conf."
    }
    resolve_resp = client.put(f"/api/incidents/{redis_inc['id']}/resolve", json=resolve_payload)
    assert resolve_resp.status_code == 200, "Resolution transition failed"
    resolved_result = resolve_resp.json()
    
    print(f"  Incident Status:      {resolved_result['status']}")
    print(f"  Generated KB Link:    {resolved_result['created_kb_id']} (Expect: KB-xxxxxx)")
    assert resolved_result['created_kb_id'] is not None, "Expected a new KB article to be created"
    
    # Verify the generated KB article details
    kb_articles = client.get("/api/kb-articles").json()
    new_kb = next((kb for kb in kb_articles if kb['id'] == resolved_result['created_kb_id']), None)
    assert new_kb is not None, "Generated KB article not found in KB store"
    print(f"  Generated KB ID:      {new_kb['id']}")
    print(f"  Generated KB Title:   {new_kb['title']}")
    print(f"  Generated KB Status:  {new_kb['status']} (Expect: Pending Approval)")
    print("  ✓ Automated KB drafting and indexing working correctly!")
    
    print("\n======================================================================")
    print("ALL INTEGRATION TESTS PASSED SUCCESSFULLY!")
    print("======================================================================")

if __name__ == "__main__":
    run_integration_tests()
