# Deploy Reranker Service to Railway - Quick Guide

## Your Current Railway Setup

```
Railway Project: dbd-market-intel
├── Service: client (Angular app)
├── Service: server-express (Node.js API)
└── Service: reranker-service (NEW - Python reranker) ← We're adding this
```

---

## Deployment Steps

### Step 1: Commit and Push (If not already done)

```bash
cd /home/eric/dev/dbd-market-intel

# Check what we're adding
git status

# Add reranker service
git add reranker-service/

# Commit
git commit -m "feat: add cross-encoder reranker microservice for AI agent

- Self-hosted MS-MARCO MiniLM L-6-v2 model (FREE)
- Flask API for semantic reranking
- Docker deployment for Railway
- Expected improvement: 64% → 80-85% pass rate
- Zero per-query costs vs API services

🤖 Generated with Claude Code
Co-Authored-By: Claude <noreply@anthropic.com>"

# Push
git push
```

### Step 2: Create New Service in Railway Dashboard

**In Railway Dashboard:**

1. Go to your **dbd-market-intel** project
2. Click "**+ New**" button
3. Select "**GitHub Repo**"
4. Choose your **dbd-market-intel** repository
5. ⚠️ **IMPORTANT:** Click "**Configure**" before deploying
6. Set **Root Directory** to: `reranker-service`
7. Railway should detect: `railway.json` and `Dockerfile` ✅
8. Click "**Deploy**"

**Railway will:**
- Build Docker image (~2-3 minutes first time)
- Download cross-encoder model during build
- Start Flask service
- Expose on Railway network

### Step 3: Configure Service Settings

**After deploy starts, in Railway dashboard:**

**Service Name:**
- Rename to: `reranker-service` (for clarity)

**Environment Variables:**
- Railway auto-sets `PORT=5000`
- **No other variables needed** (uses defaults)

**Optional - if you want different model:**
```
RERANKER_MODEL=mixedbread-ai/mxbai-rerank-large-v1
```

### Step 4: Get Private Service URL

**Railway automatically provides:**
- **Private URL:** `reranker-service.railway.internal`
- **Public URL:** `reranker-service-production.up.railway.app`

**Use the PRIVATE URL** for communication from your server-express service.

### Step 5: Update server-express Environment Variables

**In your `server-express` service settings:**

Add these environment variables:
```
RERANKER_SERVICE_URL=http://reranker-service.railway.internal:5000
CROSS_ENCODER_ENABLED=true
```

**Then redeploy server-express** (or it auto-deploys when you save env vars)

---

## That's It!

Your architecture will be:

```
Railway Private Network:
┌─────────────────────────────────────────────────┐
│                                                  │
│  client ──(HTTP)──▶ server-express              │
│                            │                     │
│                            │                     │
│                            ▼                     │
│                     reranker-service             │
│                     (Private network call)       │
│                     ~5ms latency                 │
│                                                  │
└─────────────────────────────────────────────────┘
```

**Benefits:**
- All three services in one Railway project
- Private network = fast + free + secure
- Each service scales independently
- One Railway bill (~$10-15/month for all three)

---

## Verification Steps

### 1. Check Reranker Health

```bash
# Get the public URL from Railway dashboard
curl https://reranker-service-production.up.railway.app/health

# Should return:
{
  "status": "healthy",
  "model": "cross-encoder/ms-marco-MiniLM-L-6-v2",
  "version": "1.0.0"
}
```

### 2. Test Reranking

```bash
curl -X POST https://reranker-service-production.up.railway.app/rerank \
  -H "Content-Type: application/json" \
  -d '{
    "query": "how do i add a delivery",
    "candidates": [
      {"id": "1", "text": "How to add a delivery in Ready Hub", "originalScore": 0.75},
      {"id": "2", "text": "How to delete a delivery", "originalScore": 0.70}
    ]
  }'

# Should return reranked results with scores
```

### 3. Check Server Logs

In Railway dashboard for `server-express`:
- Look for: "Cross-encoder reranking initiated"
- Confirms integration is working

---

## Troubleshooting

### "Service won't start"

**Check Railway logs:**
- Build logs: Did Docker image build successfully?
- Deploy logs: Did model download complete?

**Common issue:** First deploy takes 2-3 minutes to download model (~80MB)

### "Connection refused from server-express"

**Check:**
1. Reranker service is running (green status in Railway)
2. Environment variable uses `.railway.internal` (not public URL)
3. Both services in same Railway project

**Fix:**
```
RERANKER_SERVICE_URL=http://reranker-service.railway.internal:5000
                                             ^^^^^^^^ Must use this domain
```

### "Out of memory"

**Upgrade Railway plan:**
- Free tier: 512MB (tight, might crash)
- Starter: 8GB (plenty)

Model needs ~300-500MB RAM when loaded.

---

## Cost Summary

**Railway Free Tier:** $5/month credit
- Might cover all 3 services for dev/testing
- Reranker may sleep after inactivity

**Railway Starter (~$5/month per service):**
- Client: $5/month
- Server: $5/month
- Reranker: $5/month
- **Total: ~$15/month** for all three

**vs API rerankers:**
- Cohere/Voyage/Jina: ~$9-15/month PLUS Railway hosting
- **Self-hosting saves ~$9-15/month!**

---

## What's Already Done

✅ Python Flask service created (`app.py`)
✅ Dockerfile created
✅ Railway config created (`railway.json`)
✅ Requirements defined (`requirements.txt`)
✅ Integration service created (TypeScript)

**Ready to deploy!** Just:
1. Push to GitHub
2. Create service in Railway
3. Set root directory to `reranker-service`
4. Deploy ✅

**Time to live: ~15-20 minutes**

---

## Quick Deploy Checklist

- [ ] Files exist in `/reranker-service/` ✅ (already done)
- [ ] Push to GitHub
- [ ] Railway dashboard → New service
- [ ] Select GitHub repo
- [ ] Root directory: `reranker-service`
- [ ] Deploy and wait for build (~2-3 min)
- [ ] Add `RERANKER_SERVICE_URL` to server-express
- [ ] Redeploy server-express
- [ ] Test `/health` endpoint
- [ ] Monitor logs for "Cross-encoder reranking initiated"

**Want to proceed with deployment now or wait?**
