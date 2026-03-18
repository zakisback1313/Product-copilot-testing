FROM python:3.11-slim

WORKDIR /app

# System deps for lxml, psycopg2, pdfminer
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2-dev libxslt1-dev libpq-dev gcc curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY db/ ./db/
COPY ingestion/ ./ingestion/
COPY enrichment/ ./enrichment/
COPY llm/ ./llm/

# Secrets directory (bind-mounted at runtime — not baked into image)
RUN mkdir -p /secrets

# Entry point
CMD ["python", "-m", "ingestion.main"]
