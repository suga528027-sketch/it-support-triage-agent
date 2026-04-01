#!/bin/bash
# 1. Start the FastAPI backend in the background
echo "Starting FastAPI Backend..."
uvicorn main:app --host 0.0.0.0 --port 8000 &

# 2. Wait a few seconds for backend to warm up
sleep 5

# 3. Start the Streamlit frontend in the foreground
echo "Starting Streamlit Frontend..."
streamlit run app.py --server.port 7860 --server.address 0.0.0.0
