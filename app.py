import streamlit as st
import requests
import pandas as pd
import json
import plotly.express as px
import time
import os
import datetime

from tools import parse_raw_input

API_URL = "http://localhost:8000"

st.set_page_config(page_title="AI IT Support Triage", layout="wide")
st.title("Autonomous IT Support Triage Agent")

# Requirement constraint: cache ChromaDB if it were used directly
@st.cache_resource
def init_chroma():
    import chromadb
    return chromadb.PersistentClient(path="./chroma_data")

_ = init_chroma()

# Session State for Chat & Auto-fill
if "messages" not in st.session_state:
    st.session_state.messages = []
if "clarification_count" not in st.session_state:
    st.session_state.clarification_count = 0
if "auto_title" not in st.session_state:
    st.session_state.auto_title = ""
if "auto_desc" not in st.session_state:
    st.session_state.auto_desc = ""
if "auto_pri" not in st.session_state:
    st.session_state.auto_pri = "Medium"
if "auto_uid" not in st.session_state:
    st.session_state.auto_uid = ""

tab0, tab1, tab2, tab3 = st.tabs(["💬 Chat", "📝 Submit Ticket", "📊 Metrics Dashboard", "🗄️ Past Tickets"])

with tab0:
    st.header("Chat with IT Triage Agent")
    
    # Display message history
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if "triage_result" in msg:
                res = msg["triage_result"]
                st.success(f"Ticket Created: {res['ticket_id']} | Category: {res['final_decision']['category']} | Priority: {res['final_decision']['priority']}")
                team = res['final_decision'].get('assigned_team', res['final_decision'].get('team', 'Unknown'))
                st.write(f"Assigned to: {team}")
            else:
                st.markdown(msg["content"])
                
    if prompt := st.chat_input("Describe your IT issue..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
            
        with st.chat_message("assistant"):
            words = prompt.split()
            kws = ["error", "fail", "crash", "slow", "cannot", "not working", "access", "login", "connect", "sync", "install", "update", "password", "vpn", "network", "database", "application", "server", "email", "laptop"]
            has_kw = any(kw in prompt.lower() for kw in kws)
            vague = len(words) < 15 or not has_kw
            
            if vague and st.session_state.clarification_count < 2:
                reply = "Could you tell me which system or application is affected, and how long this has been occurring?"
                st.markdown(reply)
                st.session_state.messages.append({"role": "assistant", "content": reply})
                st.session_state.clarification_count += 1
            else:
                with st.spinner("🔍 Agent is reasoning..."):
                    parsed = parse_raw_input(prompt)
                    try:
                        res = requests.post(f"{API_URL}/triage", json={
                            "title": parsed["title"],
                            "description": parsed["description"],
                            "priority": parsed["priority_hint"],
                            "user_id": parsed["user_id_hint"]
                        }).json()
                        st.session_state.messages.append({"role": "assistant", "content": "I have triaged your ticket.", "triage_result": res})
                        st.success(f"Ticket Created: {res['ticket_id']} | Category: {res['final_decision']['category']} | Priority: {res['final_decision']['priority']}")
                        team = res['final_decision'].get('assigned_team', res['final_decision'].get('team', 'Unknown'))
                        st.write(f"Assigned to: {team}")
                    except Exception as e:
                        st.error(f"Error: {e}")

with tab1:
    st.header("Submit Support Ticket")
    
    with st.expander("📧 Auto-generate ticket from email or message"):
        raw = st.text_area("Paste raw text here")
        if st.button("Extract & Auto-Fill"):
            parsed = parse_raw_input(raw)
            st.session_state.auto_title = parsed["title"]
            st.session_state.auto_desc = parsed["description"]
            st.session_state.auto_pri = parsed["priority_hint"]
            st.session_state.auto_uid = parsed["user_id_hint"]
            st.success("✅ Ticket auto-generated from your message. Review and submit.")
            
    with st.form("ticket_form"):
        title = st.text_input("Title", value=st.session_state.auto_title)
        description = st.text_area("Description", value=st.session_state.auto_desc)
        priority = st.selectbox("Priority", ["Low", "Medium", "High", "Critical"], index=["Low", "Medium", "High", "Critical"].index(st.session_state.auto_pri) if st.session_state.auto_pri in ["Low", "Medium", "High", "Critical"] else 1)
        user_id = st.text_input("User ID (Optional)", value=st.session_state.auto_uid)
        submitted = st.form_submit_button("Submit to Agent")
        
    if submitted and title and description:
        with st.spinner("Agent is reasoning..."):
            try:
                response = requests.post(f"{API_URL}/triage", json={
                    "title": title,
                    "description": description,
                    "priority": priority,
                    "user_id": user_id
                }).json()
                
                if "error" in response:
                    st.error(response["error"])
                elif "detail" in response:
                    st.error(f"Agent API Error: {response['detail']}")
                else:
                    final_dec = response["final_decision"]
                    trace = response["trace"]
                    
                    st.success(f"Triage Complete: {response['ticket_id']} (Steps: {response['steps']})")
                    
                    sentiment = final_dec.get("sentiment", "Calm")
                    if sentiment == "Calm": st.success("🟢 Sentiment: Calm")
                    elif sentiment == "Frustrated": st.warning("🟠 Sentiment: Frustrated")
                    else: st.error("🚨 Sentiment: Angry")
                    
                    if final_dec.get("priority_bumped"):
                        st.warning("⚠️ Priority auto-upgraded due to user frustration")
                        
                    memory_note = final_dec.get("memory_note")
                    if memory_note:
                        st.info(f"🧠 Agent Memory: {memory_note}")
                    
                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("Category", final_dec.get("category"))
                    col2.metric("New Priority", final_dec.get("priority", priority))
                    
                    action_color = "normal"
                    act = final_dec.get('action')
                    if act == "escalate": action_color = "inverse"
                    if act == "auto_resolve": action_color = "off"
                    
                    col3.metric("Action", str(act).upper(), delta_color=action_color)
                    col4.metric("Assigned Team", final_dec.get("assigned_team", final_dec.get("team")))
                    
                    st.subheader("Resolution Steps")
                    for i, step in enumerate(final_dec.get("resolution_steps", final_dec.get("resolution", []))):
                        st.write(f"{i+1}. {step}")
                        
                    with st.expander("Agent Reasoning Trace", expanded=False):
                        for log in trace:
                            agent_name = log.get("agent", "Agent")
                            color = "blue"
                            if agent_name == "RAGAgent": color = "teal"
                            elif agent_name == "DecisionAgent": color = "orange"
                            
                            st.markdown(f"**<span style='color:{color};'>[{agent_name}]</span> Step {log['step']}**", unsafe_allow_html=True)
                            st.info(f"**Thought:** {log['thought']}")
                            st.code(f"Tool Call: {log['tool']} {json.dumps(log['args'])}")
                            if 'result' in log:
                                st.write("**Result:**")
                                st.json(json.loads(log['result']))
                                
                    st.subheader("Live SLA Timer")
                    timer_pl = st.empty()
                    deadline_str = final_dec.get("sla_deadline")
                    
                    if deadline_str:
                        deadline = datetime.datetime.fromisoformat(deadline_str)
                        dur_str = final_dec.get("sla_duration", "24 hours").split()[0]
                        tot_sec = int(dur_str) * 3600
                        
                        # Live loop for the UI demonstration
                        for _ in range(60): # 60 seconds demo loop
                            now = datetime.datetime.now()
                            rem_sec = (deadline - now).total_seconds()
                            
                            if rem_sec < 0:
                                timer_pl.error("🚨 SLA BREACHED")
                            else:
                                timer_str = f"Time remaining: {datetime.timedelta(seconds=int(rem_sec))}"
                                pct = rem_sec / tot_sec
                                if pct > 0.5:
                                    timer_pl.success(timer_str)
                                else:
                                    timer_pl.warning(timer_str)
                            time.sleep(1)
                                
            except Exception as e:
                st.error(f"Failed to communicate with Agent API: {str(e)}")

with tab2:
    st.header("System Metrics")
    try:
        metrics = requests.get(f"{API_URL}/metrics").json()
        
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Tickets Processed", metrics["total_tickets_processed"])
        m2.metric("Average Confidence", f"{metrics['avg_confidence']:.2f}")
        m3.metric("Average Steps/Resolution", f"{metrics['avg_steps']:.1f}")
        m4.metric("SLA Breach Rate", f"{metrics.get('sla_breach_rate', 0):.1f}%")
        
        col1, col2 = st.columns(2)
        with col1:
            if metrics["category_distribution"]:
                df_cat = pd.DataFrame(list(metrics["category_distribution"].items()), columns=["Category", "Count"])
                fig1 = px.bar(df_cat, x="Category", y="Count", title="Category Distribution")
                st.plotly_chart(fig1, use_container_width=True)
                
            if metrics["avg_steps_per_category"]:
                df_steps = pd.DataFrame(list(metrics["avg_steps_per_category"].items()), columns=["Category", "Avg Steps"])
                fig3 = px.bar(df_steps, x="Category", y="Avg Steps", title="Average Agent Steps per Category", color="Avg Steps")
                st.plotly_chart(fig3, use_container_width=True)
                
        with col2:
            if metrics["actions_breakdown"]:
                df_act = pd.DataFrame(list(metrics["actions_breakdown"].items()), columns=["Action", "Count"])
                fig2 = px.pie(df_act, values="Count", names="Action", title="Action Breakdown")
                st.plotly_chart(fig2, use_container_width=True)
                
            if "sentiment_distribution" in metrics and metrics["sentiment_distribution"]:
                df_sent = pd.DataFrame(list(metrics["sentiment_distribution"].items()), columns=["Sentiment", "Count"])
                fig4 = px.bar(df_sent, x="Sentiment", y="Count", title="Sentiment Distribution", color="Sentiment", color_discrete_map={"Calm":"green", "Frustrated":"orange", "Angry":"red"})
                st.plotly_chart(fig4, use_container_width=True)
                
            if metrics["evaluations"]:
                st.subheader("Evaluation Module")
                evals = metrics["evaluations"]
                st.metric("Accuracy", f"{evals['accuracy']:.2%}")
                st.metric("Macro F1 Factor", f"{evals['macro_f1']:.2f}")
                st.metric("Semantic Similarity (Resolution)", f"{evals['avg_resolution_semantic_similarity']:.2f}")
                
    except Exception as e:
        st.warning("Could not load metrics. Ensure API is running.")

with tab3:
    st.header("Past Processed Tickets")
    try:
        all_tickets = requests.get(f"{API_URL}/tickets").json()
        if all_tickets:
            df = pd.DataFrame(all_tickets)
            disp_df = df[["ticket_id", "title", "category", "action", "confidence", "assigned_team"]]
            st.dataframe(disp_df, use_container_width=True)
            
            st.subheader("Review Ticket Details")
            selected_ticket = st.selectbox("Select Ticket ID to View Trace", [t["ticket_id"] for t in all_tickets])
            
            if selected_ticket:
                ticket_data = next(t for t in all_tickets if t["ticket_id"] == selected_ticket)
                with st.expander("Evaluate this ticket"):
                    with st.form(f"eval_form_{selected_ticket}"):
                        corr_cat = st.text_input("Correct Category", value=ticket_data.get("correct_category", ""))
                        act_res = st.text_area("Actual Resolution", value=ticket_data.get("actual_resolution", ""))
                        if st.form_submit_button("Submit Feedback"):
                            requests.post(f"{API_URL}/feedback", json={
                                "ticket_id": selected_ticket,
                                "correct_category": corr_cat,
                                "actual_resolution": act_res
                            })
                            st.success("Feedback saved!")
                            time.sleep(1)
                            st.rerun()
                
                st.write(f"**Description:** {ticket_data['description']}")
                st.write(f"**Resolution Steps:**")
                st.json(ticket_data.get("resolution_steps", []))
                
                trace_log = ticket_data.get("trace_log", [])
                st.write("### Agent Reasoning Trace")
                for log in trace_log:
                    agent_name = log.get("agent", "Agent")
                    color = "blue"
                    if agent_name == "RAGAgent": color = "teal"
                    elif agent_name == "DecisionAgent": color = "orange"
                    
                    st.markdown(f"**<span style='color:{color};'>[{agent_name}]</span> Step {log['step']}**", unsafe_allow_html=True)
                    st.info(f"**Thought:** {log['thought']}")
                    st.code(f"Tool Call: {log['tool']} {json.dumps(log['args'])}")
                    if 'result' in log:
                         st.write(f"**Result:**")
                         st.json(json.loads(log['result']) if isinstance(log['result'], str) else log['result'])
        else:
            st.info("No tickets processed yet.")
    except Exception as e:
        st.warning(f"Could not fetch past tickets: {str(e)}")
