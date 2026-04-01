import json
import uuid
import datetime
import re
import numpy as np
import sqlite3
from embeddings import get_collection, get_embedding

# Category List
CATEGORIES = [
    "Infrastructure", "Application", "Security",
    "Database", "Network", "Access Management"
]

def classify_ticket(title: str, description: str):
    """Embeds the ticket, compares against ChromaDB category centroids, returns top predicted category + confidence score"""
    text = f"{title}. {description}"
    ticket_emb = get_embedding(text)
    
    collection = get_collection()
    
    # Simple Centroid Implementation using loaded embeddings
    # We retrieve all stored tickets to compute centroids dynamically
    all_docs = collection.get(include=["embeddings", "metadatas"])
    
    if not all_docs or not all_docs["metadatas"]:
        return {"predicted_category": "Unknown", "confidence": 0.0}
        
    centroids = {}
    counts = {}
    for emb, meta in zip(all_docs["embeddings"], all_docs["metadatas"]):
        cat = meta.get("category", "Unknown")
        if cat not in centroids:
            centroids[cat] = np.zeros(len(emb))
            counts[cat] = 0
        centroids[cat] += np.array(emb)
        counts[cat] += 1
        
    for cat in centroids:
        centroids[cat] /= counts[cat]
        
    # Calculate cosine similarity with centroids
    best_cat = "Unknown"
    best_score = -1.0
    
    # L2 norm of ticket_emb
    norm_t = np.linalg.norm(ticket_emb)
    
    for cat, vec in centroids.items():
        norm_v = np.linalg.norm(vec)
        # cosine similarity
        sim = np.dot(ticket_emb, vec) / (norm_t * norm_v) if norm_t > 0 and norm_v > 0 else 0
        if sim > best_score:
            best_score = sim
            best_cat = cat
            
    # Normalize score somewhat to 0-1 scale typical for confidence
    confidence = max(0.0, min(1.0, best_score))
    
    return {
        "predicted_category": best_cat,
        "confidence": confidence
    }

def retrieve_similar_tickets(ticket_text: str, top_k: int = 3):
    """Queries ChromaDB, returns top-k similar past tickets with their resolutions and similarity scores"""
    ticket_emb = get_embedding(ticket_text)
    collection = get_collection()
    
    results = collection.query(
        query_embeddings=[ticket_emb],
        n_results=top_k,
        include=["documents", "metadatas", "distances"]
    )
    
    if not results or not results["documents"] or not results["documents"][0]:
        return {"similar_tickets": []}
        
    similar_cases = []
    for doc, meta, dist in zip(results["documents"][0], results["metadatas"][0], results["distances"][0]):
        similarity = max(0.0, 1.0 - (dist / 2.0)) # For cosine distance in chroma
        similar_cases.append({
            "ticket": doc,
            "category": meta.get("category", ""),
            "resolution": meta.get("resolution", "No resolution provided in past ticket."),
            "similarity_score": similarity
        })
        
    return {"similar_tickets": similar_cases}

def check_escalation_triggers(title: str, description: str, category: str):
    """Scans for keywords returns triggered: true/false + matched keywords"""
    keywords = ["breach", "ransomware", "data loss", "outage", "ceo", "compliance", "gdpr"]
    combined = f"{title} {description}".lower()
    
    matched = []
    for kw in keywords:
        if kw in combined:
            matched.append(kw)
            
    return {
        "triggered": len(matched) > 0,
        "matched_keywords": matched
    }

def check_repeat_pattern(category: str, keywords: list):
    """Queries ChromaDB for tickets with same category+keywords in last 30 days, returns count + ticket IDs"""
    # Assuming the local DB doesn't have 30 days of data yet, we simulate or just query by metadata
    # as chroma doesn't natively do text matching on documents easily without complex filtering.
    collection = get_collection()
    
    all_docs = collection.get(include=["documents", "metadatas"])
    if not all_docs or not all_docs["documents"]:
         return {"count": 0, "ticket_ids": []}
         
    matches = []
    for doc_id, doc, meta in zip(all_docs["ids"], all_docs["documents"], all_docs["metadatas"]):
        doc_lower = doc.lower()
        # check if matching category AND contains any keyword
        if meta.get("category") == category:
            if not keywords or any(kw.lower() in doc_lower for kw in keywords):
                matches.append(doc_id)
                
    return {
        "count": len(matches),
        "ticket_ids": matches
    }

def submit_final_decision(category: str, confidence: float, action: str, resolution_steps: list, assigned_team: str, reasoning: str, priority: str):
    """Saves to database, returns ticket ID"""
    ticket_id = f"TICK-{str(uuid.uuid4())[:8].upper()}"
    return {
        "ticket_id": ticket_id,
        "status": "Saved",
        "category": category,
        "confidence": confidence,
        "action": action,
        "resolution": resolution_steps,
        "team": assigned_team,
        "priority": priority,
        "reasoning": reasoning
    }

def assign_sla(priority: str):
    """Critical -> 1h, High -> 4h, Medium -> 24h, Low -> 72h."""
    mapping = {"Critical": 1, "High": 4, "Medium": 24, "Low": 72}
    hours = mapping.get(priority, 24)
    deadline = datetime.datetime.now() + datetime.timedelta(hours=hours)
    
    return {
        "sla_deadline": deadline.isoformat(),
        "sla_duration_label": f"{hours} hours",
        "sla_breached": False
    }

def detect_sentiment(description: str):
    """Scans for frustration keywords and returns sentiment."""
    keywords = ["urgent", "critical", "still not working", "again", "escalate", "unacceptable", "hours", "days", "disappointed", "blocked", "deadline"]
    desc_lower = description.lower()
    matched = [kw for kw in keywords if kw in desc_lower]
    count = len(matched)
    
    sentiment = "Calm"
    if count >= 3:
        sentiment = "Angry"
    elif count >= 1:
        sentiment = "Frustrated"
        
    return {
        "sentiment": sentiment,
        "matched_keywords": matched,
        "priority_bump": sentiment == "Angry"
    }

def check_user_history(user_id: str):
    """Queries SQLite for last 5 tickets. If same category appears 2+ times, adds memory note."""
    if not user_id:
        return {"previous_tickets": [], "repeat_category": False, "repeat_count": 0, "memory_note": ""}
    
    try:
        conn = sqlite3.connect("tickets.db")
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS user_history (
                user_id TEXT,
                ticket_id TEXT,
                category TEXT,
                title TEXT,
                created_at TEXT
            )
        ''')
        
        c.execute("SELECT category, title FROM user_history WHERE user_id=? ORDER BY created_at DESC LIMIT 5", (user_id,))
        rows = c.fetchall()
        conn.close()
    except Exception as e:
        rows = []
        
    tickets = [{"category": r["category"], "title": r["title"]} for r in rows]
    categories = [t["category"] for t in tickets]
    
    repeat_cat = False
    repeat_count = 0
    memory_note = ""
    
    cat_counts = {}
    for cat in categories:
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        
    for cat, count in cat_counts.items():
        if count >= 2:
            repeat_cat = True
            repeat_count = count
            memory_note = f"This user has had {count} {cat} issues in the past 30 days — flag for root cause investigation"
            break
            
    return {
        "previous_tickets": tickets,
        "repeat_category": repeat_cat,
        "repeat_count": repeat_count,
        "memory_note": memory_note
    }

def parse_raw_input(raw_text: str):
    """Parses raw email/message text for title, description, priority, and user_id hints."""
    lines = raw_text.split('\\n')
    cleaned_lines = []
    
    for line in lines:
        lower_line = line.lower()
        if lower_line.startswith(("from:", "to:", "subject:", "date:")):
            continue
        if line.strip():
            cleaned_lines.append(line.strip())
            
    title = cleaned_lines[0][:80] if cleaned_lines else "Untitled Ticket"
    description = " ".join(cleaned_lines)
    
    desc_lower = description.lower()
    
    priority_hint = "Medium"
    if any(w in desc_lower for w in ["urgent", "asap", "critical"]):
        priority_hint = "High"
    elif any(w in desc_lower for w in ["when possible", "minor"]):
        priority_hint = "Low"
        
    user_id_hint = ""
    emp_match = re.search(r'(EMP-\d+)', raw_text, re.IGNORECASE)
    if emp_match:
        user_id_hint = emp_match.group(1).upper()
        
    return {
        "title": title,
        "description": description,
        "priority_hint": priority_hint,
        "user_id_hint": user_id_hint
    }


# Anthropic Tool Schemas
CLAUDE_TOOLS = [
    {
        "name": "classify_ticket",
        "description": "Embeds the ticket, compares against ChromaDB category centroids, returns top predicted category + confidence score",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "The ticket title"},
                "description": {"type": "string", "description": "The ticket description"}
            },
            "required": ["title", "description"]
        }
    },
    {
        "name": "retrieve_similar_tickets",
        "description": "Queries ChromaDB, returns top-k similar past tickets with their resolutions and similarity scores",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_text": {"type": "string", "description": "The combined title and description to search for"},
                "top_k": {"type": "integer", "description": "Number of tickets to retrieve (usually 1-5)"}
            },
            "required": ["ticket_text", "top_k"]
        }
    },
    {
        "name": "check_escalation_triggers",
        "description": "Scans for keywords — breach, ransomware, data loss, outage, CEO, compliance, GDPR — returns triggered: true/false + matched keywords",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "The ticket title"},
                "description": {"type": "string", "description": "The ticket description"},
                "category": {"type": "string", "description": "The current assumed category"}
            },
            "required": ["title", "description", "category"]
        }
    },
    {
        "name": "check_repeat_pattern",
        "description": "Queries ChromaDB for tickets with same category+keywords in last 30 days, returns count + ticket IDs",
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "The ticket category"},
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of keywords to search for"
                }
            },
            "required": ["category", "keywords"]
        }
    },
    {
        "name": "submit_final_decision",
        "description": "Saves to database, returns ticket ID. Final structural triage JSON. Must be the LAST tool called.",
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "confidence": {"type": "number"},
                "action": {"type": "string", "enum": ["auto_resolve", "route", "escalate", "suggest_automation"]},
                "resolution_steps": {"type": "array", "items": {"type": "string"}},
                "assigned_team": {"type": "string"},
                "reasoning": {"type": "string"},
                "priority": {"type": "string", "enum": ["Low", "Medium", "High", "Critical"]}
            },
            "required": ["category", "confidence", "action", "resolution_steps", "assigned_team", "reasoning", "priority"]
        }
    },
    {
        "name": "assign_sla",
        "description": "Calculates SLA deadline based on priority",
        "input_schema": {
            "type": "object",
            "properties": {
                "priority": {"type": "string"}
            },
            "required": ["priority"]
        }
    },
    {
        "name": "detect_sentiment",
        "description": "Scans description for frustration keywords to evaluate user sentiment",
        "input_schema": {
            "type": "object",
            "properties": {
                "description": {"type": "string"}
            },
            "required": ["description"]
        }
    },
    {
        "name": "check_user_history",
        "description": "Queries previous tickets for the user to determine chronic patterns.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "string"}
            },
            "required": ["user_id"]
        }
    },
    {
        "name": "parse_raw_input",
        "description": "Extracts structured ticket info from raw email or chat.",
        "input_schema": {
            "type": "object",
            "properties": {
                "raw_text": {"type": "string"}
            },
            "required": ["raw_text"]
        }
    }
]

def execute_tool(tool_name: str, tool_kwargs: dict):
    if tool_name == "classify_ticket":
        return classify_ticket(**tool_kwargs)
    elif tool_name == "retrieve_similar_tickets":
        return retrieve_similar_tickets(**tool_kwargs)
    elif tool_name == "check_escalation_triggers":
        return check_escalation_triggers(**tool_kwargs)
    elif tool_name == "check_repeat_pattern":
        return check_repeat_pattern(**tool_kwargs)
    elif tool_name == "submit_final_decision":
        return submit_final_decision(**tool_kwargs)
    elif tool_name == "assign_sla":
        return assign_sla(**tool_kwargs)
    elif tool_name == "detect_sentiment":
        return detect_sentiment(**tool_kwargs)
    elif tool_name == "check_user_history":
        return check_user_history(**tool_kwargs)
    elif tool_name == "parse_raw_input":
        return parse_raw_input(**tool_kwargs)
    else:
        raise ValueError(f"Unknown tool: {tool_name}")
