---
title: IT Triage Agent
emoji: 🤖
colorFrom: blue
colorTo: indigo
sdk: docker
pinned: false
---

# AI IT Support Ticket Triage Agent

This is a true AI Agent for IT Support using the ReAct (Reason-Act-Observe) pattern. It relies on Claude's tool use (function calling) capabilities to autonomously reason through IT tickets and interact with a mock persistent state (ChromaDB + SQLite).

## Architecture
- **Backend:** FastAPI
- **Agent:** Anthropic Claude 3.5 Sonnet using Tool Use (ReAct loop)
- **Vector DB:** ChromaDB
- **Embeddings:** `sentence-transformers` (`all-MiniLM-L6-v2`)
- **Frontend:** Streamlit

## Setup Instructions

1. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure API Key**
   Edit the `.env` file and insert your actual `ANTHROPIC_API_KEY`:
   ```env
   ANTHROPIC_API_KEY=sk-ant-api03...
   ```

3. **Seed Database**
   Generate 60 synthetic IT tickets and embed them into ChromaDB:
   ```bash
   python seed_data.py
   ```

4. **Start the FastAPI Backend**
   Starts the backend on `localhost:8000`:
   ```bash
   uvicorn main:app --reload
   ```

5. **Start the Streamlit UI**
   Open a new terminal and run:
   ```bash
   streamlit run app.py
   ```

## Agent Tools
Claude uses these 5 tools to handle tickets:
- `classify_ticket`: Compare against historic categorizations.
- `retrieve_similar_tickets`: Pull resolutions from past tickets.
- `check_escalation_triggers`: Detect terms like 'ransomware' or 'breach'.
- `check_repeat_pattern`: Detect multiple identical incidents.
- `submit_final_decision`: Persist triage actions to the DB.

## Evaluation Module
You can use the **Past Tickets** tab to evaluate processed tickets. When you add Actual Feedback, the Metrics Dashboard recalculates macro-F1, Accuracy, and Semantic Similarity via `scikit-learn`.
