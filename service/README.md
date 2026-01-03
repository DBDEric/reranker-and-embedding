# Cross-Encoder Reranker Service

Lightweight Python microservice for semantic reranking using cross-encoder models.

## Model

**Default:** `cross-encoder/ms-marco-MiniLM-L-6-v2`
- Performance: 74.30 NDCG@10, 39.01 MRR@10
- Size: 80MB
- Speed: ~55ms for 10 candidates
- Cost: FREE

**Alternative:** Set `RERANKER_MODEL` environment variable to use:
- `cross-encoder/ms-marco-MiniLM-L-12-v2` (better accuracy, slower)
- `mixedbread-ai/mxbai-rerank-large-v1` (best open-source, 57.49 BEIR)
- `jinaai/jina-reranker-v2-base-multilingual` (multilingual, very fast)

## Deployment on Railway

### Option A: Separate Service (Recommended)

**Deploy as separate Railway service:**

```bash
# In Railway:
1. New Service → Deploy from GitHub
2. Select: /reranker-service directory
3. Railway auto-detects Dockerfile
4. Service starts automatically
5. Gets private URL: reranker-service.railway.internal
```

**Environment Variables:**
```
PORT=5000
RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
```

**From Node.js service:**
```typescript
// Use Railway's private network (free, fast, secure)
const RERANKER_URL = process.env.RERANKER_SERVICE_URL || 'http://reranker-service.railway.internal:5000';
```

### Option B: Single Dockerfile (Alternative)

**Combine both services in one container:**
- Run Node.js on port 3000
- Run Python on port 5000
- Use supervisor to manage both processes

**Recommended:** Option A (separate services) for better separation

## API Endpoints

### POST /rerank

**Request:**
```json
{
  "query": "How do I add a delivery?",
  "candidates": [
    {
      "id": "article-1",
      "text": "How to add a delivery in Ready Hub",
      "originalScore": 0.75
    },
    {
      "id": "article-2",
      "text": "How to delete a delivery",
      "originalScore": 0.68
    }
  ]
}
```

**Response:**
```json
{
  "results": [
    {
      "id": "article-1",
      "score": 0.91,
      "originalScore": 0.75
    },
    {
      "id": "article-2",
      "score": 0.23,
      "originalScore": 0.68
    }
  ],
  "count": 2,
  "model": "cross-encoder/ms-marco-MiniLM-L-6-v2"
}
```

### GET /health

Returns service status and model info.

## Local Testing

```bash
# Install dependencies
pip install -r requirements.txt

# Run locally
python app.py

# Test
curl -X POST http://localhost:5000/rerank \
  -H "Content-Type: application/json" \
  -d '{
    "query": "test query",
    "candidates": [
      {"id": "1", "text": "relevant text", "originalScore": 0.7}
    ]
  }'
```

## Railway Resource Usage

**Expected resources:**
- Memory: ~300-500MB (model + Flask)
- CPU: ~10-15% at 100 queries/min
- Startup time: ~30-40 seconds (model loading)

**Railway free tier:** Should be sufficient for development
**Railway pro:** Recommended for production (better resources)

## Performance

**Latency:**
- Cold start: ~30-40s (first request after deploy)
- Warm requests: ~50-100ms for 10 candidates
- Batch requests: ~200-300ms for 5 queries

**Throughput:**
- ~1,800 documents/second (model benchmark)
- ~180 queries/second with 10 candidates each
- More than enough for typical usage

## Cost on Railway

**Free Tier:**
- $5 credit/month
- Sufficient for development/testing
- May sleep after inactivity

**Pro Plan (~$5-10/month):**
- Always on
- Better resources
- Production-ready

**Total cost:**
- Development: $0 (free tier)
- Production: ~$5-10/month (Railway hosting)
- Model: $0 (open-source)
- **Much cheaper than API services!**
