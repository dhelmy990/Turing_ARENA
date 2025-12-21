FROM python:3.11-slim

WORKDIR /app

# Install slim dependencies (no vector store - much smaller image)
COPY requirements-railway.txt .
RUN pip install --no-cache-dir -r requirements-railway.txt

# Copy application code
COPY . .

# Create data directory
RUN mkdir -p /app/data

# Disable vector store by default in container
ENV DISABLE_VECTOR_STORE=true

# Run the bot
CMD ["python", "bot.py"]
