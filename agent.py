import os
import json
import time
import anthropic
from tools import execute_tool, CLAUDE_TOOLS

def is_mock_mode():
    return os.getenv("MOCK_MODE", "true").lower() == "true" or not os.getenv("ANTHROPIC_API_KEY")

def run_live_claude(system_prompt, messages, allowed_tools):
    """Generic ReAct loop for Live Claude API"""
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    
    # Filter tools
    tools_to_use = [t for t in CLAUDE_TOOLS if t["name"] in allowed_tools]
    
    step_count = 0
    MAX_STEPS = 5
    trace_log = []
    final_json = None
    
    while step_count < MAX_STEPS:
        step_count += 1
        response = client.messages.create(
            model="claude-3-5-sonnet-20240620",
            max_tokens=4096,
            system=system_prompt,
            messages=messages,
            tools=tools_to_use
        )
        
        thought_text = ""
        tool_results_for_api = []
        
        for block in response.content:
            if block.type == "text":
                thought_text += block.text + "\\n"
            elif block.type == "tool_use":
                tool_name = block.name
                tool_args = block.input
                tool_id = block.id
                
                try:
                    result = execute_tool(tool_name, tool_args)
                    result_str = json.dumps(result, indent=2)
                except Exception as e:
                    result_str = f"Error: {str(e)}"
                    result = {}
                
                trace_log.append({
                    "step": step_count,
                    "thought": thought_text.strip(),
                    "tool": tool_name,
                    "args": tool_args,
                    "result": json.dumps(result)
                })
                
                tool_results_for_api.append({
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": result_str
                })
                
                if tool_name == "submit_final_decision":
                    final_json = result
        
        messages.append({"role": "assistant", "content": response.content})
        
        if final_json is not None or not tool_results_for_api:
            break
            
        messages.append({
            "role": "user",
            "content": tool_results_for_api
        })
        
    return {
        "final_decision": final_json,
        "trace": trace_log,
        "steps": step_count
    }

def run_agent(title: str, description: str, priority: str, user_id: str = ""):
    """Legacy single-agent run. Kept/updated for Mock Mode backward compatibility."""
    if not is_mock_mode():
        system = "You are a single autonomous IT support triage agent."
        msgs = [{"role": "user", "content": f"Title: {title}\\nDesc: {description}\\nPri: {priority}\\nUser: {user_id}"}]
        return run_live_claude(system, msgs, [t["name"] for t in CLAUDE_TOOLS])

    trace_log = []
    
    time.sleep(1)
    # Detect Sentiment
    trace_log.append({
        "step": 1,
        "thought": "Before classifying, I should assess the user's emotional state to determine if priority needs adjustment.",
        "tool": "detect_sentiment",
        "args": {"description": description},
        "result": json.dumps(execute_tool("detect_sentiment", {"description": description}))
    })
    
    # Assign SLA
    time.sleep(1)
    trace_log.append({
        "step": 2,
        "thought": "I need to assign an SLA deadline based on priority before routing.",
        "tool": "assign_sla",
        "args": {"priority": priority},
        "result": json.dumps(execute_tool("assign_sla", {"priority": priority}))
    })
    
    # Classify Ticket
    time.sleep(1)
    trace_log.append({
        "step": 3,
        "thought": f"I need to classify this {priority} priority ticket into one of the 6 core categories.",
        "tool": "classify_ticket",
        "args": {"title": title, "description": description},
        "result": json.dumps(execute_tool("classify_ticket", {"title": title, "description": description}))
    })
    
    # Check History
    if user_id:
        time.sleep(1)
        trace_log.append({
            "step": 4,
            "thought": "Let me check if this user has a history of similar issues before making my routing decision.",
            "tool": "check_user_history",
            "args": {"user_id": user_id},
            "result": json.dumps(execute_tool("check_user_history", {"user_id": user_id}))
        })
        
    final_args = {
        "category": "General", 
        "confidence": 0.8, 
        "action": "route", 
        "resolution_steps": ["Mocked mono-agent resolution"], 
        "assigned_team": "IT Support", 
        "reasoning": "Mock mode reasoning.",
        "priority": priority
    }
    
    return {
        "final_decision": final_args,
        "trace": trace_log,
        "steps": len(trace_log)
    }
