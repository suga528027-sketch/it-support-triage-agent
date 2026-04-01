# Use the official Python image
FROM python:3.9-slim

# Set working directory
WORKDIR /app

# Install system dependencies for ChromaDB and SQLite
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    software-properties-common \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy local files to container
COPY . .

# Install Python requirements
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download the embedding model so it's ready on start
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Ensure start.sh is executable
RUN chmod +x start.sh

# Expose ports for both services (7860 is HF's default)
EXPOSE 8000
EXPOSE 7860

# Run the startup script
CMD ["./start.sh"]
