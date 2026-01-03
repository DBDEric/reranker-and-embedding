FROM python:3.11-slim

WORKDIR /app

# Copy requirements and install dependencies
COPY service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download model during build (caching layer)
RUN python -c "from sentence_transformers import CrossEncoder; CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"

# Copy application
COPY service/app.py .

# Expose port
EXPOSE 5000

# Run the application
CMD ["python", "app.py"]
