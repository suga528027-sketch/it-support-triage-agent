import os
from dotenv import load_dotenv
import traceback

load_dotenv()

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import sqlite3
import json
from sklearn.metrics import accuracy_score, f1_score
from orchestrator import Orchestrator
from embeddings import get_embedding
import numpy as np

app = FastAPI(title="IT Support Triage Agent API")

# Setup SQLite for completed tickets & metrics
def init_db():
    conn = sqlite3.connect("tickets.db")
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS processed_tickets (
            ticket_id TEXT PRIMARY KEY,
            title TEXT,
            description TEXT,
            priority TEXT,
            category TEXT,
            confidence REAL,
            action TEXT,
            resolution_steps TEXT,
            assigned_team TEXT,
            reasoning TEXT,
            trace_log TEXT,
            steps INTEGER,
            correct_category TEXT,
            actual_resolution TEXT
        )
    ''')
    
    # Use try-except block to safely add columns (if they already exist, it ignores the error)
    columns_to_add = [
        "sla_deadline TEXT",
        "sla_duration TEXT",
        "sla_breached INTEGER",
        "sentiment TEXT"
    ]
    for col in columns_to_add:
        try:
            c.execute(f"ALTER TABLE processed_tickets ADD COLUMN {col}")
        except sqlite3.OperationalError:
            pass
            
    conn.commit()
    conn.close()

init_db()

class TicketRequest(BaseModel):
    title: str
    description: str
    priority: str
    user_id: str = ""

class FeedbackRequest(BaseModel):
    ticket_id: str
    correct_category: str
    actual_resolution: str = ""

@app.post("/triage")
def triage_ticket(req: TicketRequest):
    # Run the orchestrator
    try:
        result = Orchestrator().run(req.title, req.description, req.priority, req.user_id)
    except Exception as e:
        print("CRITICAL AGENT ERROR:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
        
    final_dec = result.get("final_decision", {})
    trace = result.get("trace", [])
    steps = result.get("steps", 0)
    
    if not final_dec:
        return {"error": "Agent failed to reach a final decision in the given steps.", "trace": trace}
        
    ticket_id = final_dec.get("ticket_id", "UNKNOWN")
    
    # Save to sqlite
    conn = sqlite3.connect("tickets.db")
    c = conn.cursor()
    c.execute('''
        INSERT INTO processed_tickets (
            ticket_id, title, description, priority, category, confidence,
            action, resolution_steps, assigned_team, reasoning, trace_log, steps,
            sla_deadline, sla_duration, sla_breached, sentiment
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        ticket_id, req.title, req.description, req.priority,
        final_dec.get("category"), final_dec.get("confidence"),
        final_dec.get("action"), json.dumps(final_dec.get("resolution_steps", [])),
        final_dec.get("assigned_team"), final_dec.get("reasoning"),
        json.dumps(trace), steps,
        final_dec.get("sla_deadline"), final_dec.get("sla_duration"),
        1 if final_dec.get("sla_breached") else 0, final_dec.get("sentiment")
    ))
    conn.commit()
    conn.close()
    
    return {
        "ticket_id": ticket_id,
        "final_decision": final_dec,
        "trace": trace,
        "steps": steps
    }

@app.get("/tickets")
def get_tickets():
    conn = sqlite3.connect("tickets.db")
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM processed_tickets ORDER BY rowid DESC")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    
    # Parse JSON fields
    for r in rows:
        if r["resolution_steps"]:
            try: r["resolution_steps"] = json.loads(r["resolution_steps"])
            except: pass
        if r["trace_log"]:
            try: r["trace_log"] = json.loads(r["trace_log"])
            except: pass
    return rows

@app.post("/feedback")
def submit_feedback(req: FeedbackRequest):
    conn = sqlite3.connect("tickets.db")
    c = conn.cursor()
    c.execute("UPDATE processed_tickets SET correct_category=?, actual_resolution=? WHERE ticket_id=?", 
              (req.correct_category, req.actual_resolution, req.ticket_id))
    conn.commit()
    conn.close()
    return {"status": "Feedback saved"}

@app.get("/metrics")
def get_metrics():
    conn = sqlite3.connect("tickets.db")
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT category, correct_category, resolution_steps, actual_resolution FROM processed_tickets WHERE correct_category IS NOT NULL AND correct_category != ''")
    rows = [dict(r) for r in c.fetchall()]
    
    c.execute("SELECT * FROM processed_tickets")
    all_rows = [dict(r) for r in c.fetchall()]
    conn.close()
    
    # Basic metrics
    total_tickets = len(all_rows)
    avg_confidence = sum([r["confidence"] for r in all_rows if r["confidence"]]) / total_tickets if total_tickets > 0 else 0
    avg_steps = sum([r["steps"] for r in all_rows if r["steps"]]) / total_tickets if total_tickets > 0 else 0
    breached_count = sum([1 for r in all_rows if r.get("sla_breached", 0) == 1])
    sla_breach_rate = (breached_count / total_tickets * 100) if total_tickets > 0 else 0
    
    # Action Breakdown
    actions = {}
    for r in all_rows:
        act = r.get("action", "unknown")
        actions[act] = actions.get(act, 0) + 1
        
    # Steps per category
    cat_steps = {}
    cat_counts = {}
    cat_dist = {}
    for r in all_rows:
        cat = r.get("category", "Unknown")
        cat_dist[cat] = cat_dist.get(cat, 0) + 1
        cat_steps[cat] = cat_steps.get(cat, 0) + r.get("steps", 0)
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        
    avg_steps_per_category = {k: v / cat_counts[k] for k, v in cat_steps.items()}
    
    # Sentiment distribution
    sentiment_dist = {}
    for r in all_rows:
        sent = r.get("sentiment", "Unknown")
        sentiment_dist[sent] = sentiment_dist.get(sent, 0) + 1
    
    metrics = {
        "total_tickets_processed": total_tickets,
        "avg_confidence": avg_confidence,
        "avg_steps": avg_steps,
        "sla_breach_rate": sla_breach_rate,
        "actions_breakdown": actions,
        "category_distribution": cat_dist,
        "avg_steps_per_category": avg_steps_per_category,
        "sentiment_distribution": sentiment_dist,
        "evaluations": []
    }
    
    if len(rows) > 0:
        y_pred = [r["category"] for r in rows]
        y_true = [r["correct_category"] for r in rows]
        
        acc = accuracy_score(y_true, y_pred)
        f1 = f1_score(y_true, y_pred, average="macro", zero_division=0)
        
        # Calculate semantic similarity of resolutions
        sims = []
        for r in rows:
            if r["actual_resolution"] and r["resolution_steps"]:
                try:
                    res_steps_text = " ".join(json.loads(r["resolution_steps"]))
                except:
                    res_steps_text = r["resolution_steps"]
                
                emb1 = get_embedding(res_steps_text)
                emb2 = get_embedding(r["actual_resolution"])
                
                n1 = np.linalg.norm(emb1)
                n2 = np.linalg.norm(emb2)
                sim = np.dot(emb1, emb2) / (n1 * n2) if n1 > 0 and n2 > 0 else 0
                sims.append(sim)
                
        avg_res_sim = sum(sims) / len(sims) if sims else 0
        
        metrics["evaluations"] = {
            "evaluated_count": len(rows),
            "accuracy": acc,
            "macro_f1": f1,
            "avg_resolution_semantic_similarity": avg_res_sim
        }
        
    return metrics
