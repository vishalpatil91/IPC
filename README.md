# Incident Management Agentic AI Workflow

This is an automated backend application designed to streamline IT incident management. When a new incident is created, this system uses a LangChain RAG pipeline with ChromaDB and OpenAI (GPT-4o) combined with a Microsoft Semantic Kernel setup (featuring Stdio and HTTP/SSE MCP connectors) to analyze the issue and automate ticket updates.

## Features

1. **RAG Pipeline (ChromaDB + LangChain)**: Searches historical incidents to identify similarities.
2. **AI Classification & Routing**: Predicts Category, Priority, Impact, and Assignment Group.
3. **Automated Root Cause Analysis (RCA)**: Identifies the technical issue and records detailed findings.
4. **Resolution Patterns**: Discovers matching resolution steps from similar past incidents.
5. **Recurring Pattern Grouping (Problems)**: Links new incidents to existing problems. If recurring incidents cross the threshold (default: 3), a new **Problem Record** is automatically created and all related incidents are linked to it.
6. **Auto Change Request Drafting (RFC)**: Detects if the resolution historically requires a change. If so, it drafts a **Change Request** (status `Submitted for Approval`) and links it to the incident.
7. **Semantic Kernel MCP & Custom Plugins**: Demonstrates how to register native plugins via `KernelPlugin` and Model Context Protocol (MCP) servers via `MCPStdioPlugin` and `MCPStreamableHttpPlugin`.

---

## Installation & Setup

### 1. Requirements

Ensure you have Python 3.8+ installed.

### 2. Set Up Virtual Environment

Create and activate a virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install Dependencies

Install the required packages (this includes the `mcp` extras for Semantic Kernel):

```powershell
pip install -r requirements.txt
```

### 4. Configuration

Rename/copy `.env.example` to `.env`:

```powershell
copy .env.example .env
```

Edit `.env` to include your OpenAI API key:

```env
OPENAI_API_KEY=your-actual-openai-key
```

*Note: If no API key is specified, the application will gracefully run in offline fallback mode with simulated AI decisions, ensuring you can still test the entire workflow.*

---

## Running the Application

To launch the FastAPI server:

```powershell
python run.py
```

The server will start at `http://127.0.0.1:8000`.

### REST Endpoints

- **`POST /api/incidents`**: Creates an incident and triggers the agentic analysis.
- **`GET /api/incidents`**: Lists all incidents.
- **`GET /api/problems`**: Lists all problems.
- **`GET /api/changes`**: Lists all changes.
- **`POST /api/seed`**: Seeds the datastores with realistic historical incidents for immediate testing.

---

## Testing the Workflow

We have provided a comprehensive integration test suite `test_flow.py` using FastAPI's `TestClient` to verify the whole system in-memory.

To run the integration tests:

```powershell
python test_flow.py
```
