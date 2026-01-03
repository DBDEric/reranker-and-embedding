"""
Cross-Encoder Reranker Microservice
DRY: Lightweight Python service for semantic reranking
Model: MS-MARCO MiniLM L-6-v2 (industry standard, FREE)

Deployed on Railway alongside Node.js AI agent service
Internal communication via private Railway network
"""

from flask import Flask, request, jsonify
from sentence_transformers import CrossEncoder
from fastembed import SparseTextEmbedding
from functools import wraps, lru_cache
import logging
import os
import numpy as np
import hashlib
import json
from datetime import datetime, timedelta

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# API Key Authentication
API_KEY = os.getenv('RERANKER_API_KEY')

def require_api_key(f):
    """Decorator to require API key authentication"""
    @wraps(f)
    def decorated(*args, **kwargs):
        provided_key = request.headers.get('X-API-Key')

        if not API_KEY:
            logger.warning('RERANKER_API_KEY not set - API is unprotected!')
            return jsonify({'error': 'Server misconfigured: API key not set'}), 500

        if not provided_key:
            logger.warning('Request missing X-API-Key header')
            return jsonify({'error': 'Missing X-API-Key header'}), 401

        if provided_key != API_KEY:
            logger.warning('Invalid API key attempt')
            return jsonify({'error': 'Invalid API key'}), 401

        return f(*args, **kwargs)
    return decorated

# Initialize cross-encoder model
# Supported models:
# - cross-encoder/ms-marco-MiniLM-L-6-v2 (fast, English-only, 74.3 NDCG@10)
# - BAAI/bge-reranker-v2-m3 (better quality, multilingual, 78.0+ NDCG@10)
MODEL_NAME = os.getenv('RERANKER_MODEL', 'cross-encoder/ms-marco-MiniLM-L-6-v2')
logger.info(f'Loading cross-encoder model: {MODEL_NAME}')

try:
    model = CrossEncoder(MODEL_NAME)
    logger.info(f'Model loaded successfully: {MODEL_NAME}')
except Exception as e:
    logger.error(f'Failed to load model: {e}')
    raise

# Load FastEmbed BM25 model for sparse vectors
FASTEMBED_MODEL = 'Qdrant/bm25'
logger.info(f'Loading FastEmbed BM25 model: {FASTEMBED_MODEL}')
try:
    bm25_model = SparseTextEmbedding(model_name=FASTEMBED_MODEL)
    logger.info(f'FastEmbed BM25 loaded successfully')
except Exception as e:
    logger.error(f'Failed to load FastEmbed: {e}')
    raise

# Simple in-memory cache for reranking results
# Cache keys: hash(query + candidate_ids)
# TTL: 5 minutes (good for repeated searches during active sessions)
CACHE_TTL_SECONDS = int(os.getenv('CACHE_TTL_SECONDS', '300'))
CACHE_MAX_SIZE = int(os.getenv('CACHE_MAX_SIZE', '1000'))
CACHE_ENABLED = os.getenv('CACHE_ENABLED', 'true').lower() == 'true'

cache = {}
cache_stats = {'hits': 0, 'misses': 0}

logger.info(f'Cache configuration: enabled={CACHE_ENABLED}, ttl={CACHE_TTL_SECONDS}s, max_size={CACHE_MAX_SIZE}')

def get_cache_key(query: str, candidate_ids: list) -> str:
    """Generate cache key from query and candidate IDs"""
    # Use sorted candidate IDs to ensure consistent cache keys
    cache_input = f"{query}::{','.join(sorted(candidate_ids))}"
    return hashlib.md5(cache_input.encode()).hexdigest()

def get_from_cache(cache_key: str):
    """Get cached result if not expired"""
    if not CACHE_ENABLED:
        return None

    if cache_key in cache:
        cached_data, expiry = cache[cache_key]
        if datetime.now() < expiry:
            cache_stats['hits'] += 1
            logger.info(f'Cache HIT: {cache_key[:8]}... (hits: {cache_stats["hits"]}, misses: {cache_stats["misses"]})')
            return cached_data
        else:
            # Expired, remove from cache
            del cache[cache_key]

    cache_stats['misses'] += 1
    return None

def set_in_cache(cache_key: str, data):
    """Store result in cache with TTL"""
    if not CACHE_ENABLED:
        return

    expiry = datetime.now() + timedelta(seconds=CACHE_TTL_SECONDS)
    cache[cache_key] = (data, expiry)

    # Simple cache eviction: keep max configured entries
    if len(cache) > CACHE_MAX_SIZE:
        # Remove oldest 10% of entries
        evict_count = max(1, CACHE_MAX_SIZE // 10)
        sorted_keys = sorted(cache.keys(), key=lambda k: cache[k][1])
        for key in sorted_keys[:evict_count]:
            del cache[key]
        logger.info(f'Cache eviction: removed {evict_count} oldest entries')

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    cache_hit_rate = 0
    total_requests = cache_stats['hits'] + cache_stats['misses']
    if total_requests > 0:
        cache_hit_rate = (cache_stats['hits'] / total_requests) * 100

    return jsonify({
        'status': 'healthy',
        'reranker_model': MODEL_NAME,
        'sparse_model': FASTEMBED_MODEL,
        'version': '1.0.0',
        'cache': {
            'size': len(cache),
            'hits': cache_stats['hits'],
            'misses': cache_stats['misses'],
            'hit_rate_percent': round(cache_hit_rate, 2),
            'ttl_seconds': CACHE_TTL_SECONDS
        }
    })

@app.route('/rerank', methods=['POST'])
@require_api_key
def rerank():
    """
    Rerank candidates using cross-encoder

    Request body:
    {
        "query": "user question",
        "candidates": [
            { "id": "article-1", "text": "title and excerpt", "originalScore": 0.75 },
            { "id": "article-2", "text": "title and excerpt", "originalScore": 0.72 },
            ...
        ]
    }

    Response:
    {
        "results": [
            { "id": "article-2", "score": 0.89, "originalScore": 0.72 },
            { "id": "article-1", "score": 0.81, "originalScore": 0.75 },
            ...
        ],
        "count": 10,
        "model": "cross-encoder/ms-marco-MiniLM-L-6-v2"
    }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400

        query = data.get('query')
        candidates = data.get('candidates', [])

        if not query:
            return jsonify({'error': 'Query is required'}), 400

        if not candidates:
            return jsonify({'error': 'Candidates are required'}), 400

        if len(candidates) > 100:
            return jsonify({'error': 'Maximum 100 candidates allowed'}), 400

        # Check cache first
        candidate_ids = [c['id'] for c in candidates]
        cache_key = get_cache_key(query, candidate_ids)
        cached_result = get_from_cache(cache_key)

        if cached_result is not None:
            logger.info(f'Returning cached reranking result')
            return jsonify(cached_result)

        logger.info(f'Reranking {len(candidates)} candidates for query: {query[:50]}...')

        # Prepare input pairs for cross-encoder
        pairs = [[query, candidate['text']] for candidate in candidates]

        # Get scores from cross-encoder
        # Returns raw logits (can be negative), need sigmoid normalization
        raw_scores = model.predict(pairs)

        # Normalize to 0-1 using sigmoid
        # This makes scores comparable to cosine similarity from bi-encoder
        scores = 1 / (1 + np.exp(-np.array(raw_scores)))

        # Convert numpy array to list and combine with candidates
        results = [
            {
                'id': candidate['id'],
                'score': float(scores[i]),
                'originalScore': candidate.get('originalScore', 0),
                'text': candidate['text'][:100] + '...' if len(candidate['text']) > 100 else candidate['text']
            }
            for i, candidate in enumerate(candidates)
        ]

        # Sort by cross-encoder score (descending)
        results.sort(key=lambda x: x['score'], reverse=True)

        logger.info(f'Reranking complete. Top score: {results[0]["score"]:.4f}')

        # Prepare response
        response_data = {
            'results': results,
            'count': len(results),
            'model': MODEL_NAME
        }

        # Cache the result
        set_in_cache(cache_key, response_data)

        return jsonify(response_data)

    except Exception as e:
        logger.error(f'Reranking failed: {e}')
        return jsonify({'error': str(e)}), 500

@app.route('/batch-rerank', methods=['POST'])
@require_api_key
def batch_rerank():
    """
    Rerank multiple queries at once (batch processing)

    Request body:
    {
        "queries": [
            {
                "query": "question 1",
                "candidates": [...]
            },
            {
                "query": "question 2",
                "candidates": [...]
            }
        ]
    }
    """
    try:
        data = request.get_json()
        queries = data.get('queries', [])

        if not queries:
            return jsonify({'error': 'Queries are required'}), 400

        if len(queries) > 10:
            return jsonify({'error': 'Maximum 10 queries per batch'}), 400

        all_results = []

        for query_data in queries:
            query = query_data.get('query')
            candidates = query_data.get('candidates', [])

            pairs = [[query, c['text']] for c in candidates]
            raw_scores = model.predict(pairs)
            scores = 1 / (1 + np.exp(-np.array(raw_scores)))

            results = [
                {
                    'id': candidates[i]['id'],
                    'score': float(scores[i]),
                    'originalScore': candidates[i].get('originalScore', 0)
                }
                for i in range(len(candidates))
            ]

            results.sort(key=lambda x: x['score'], reverse=True)
            all_results.append(results)

        return jsonify({
            'results': all_results,
            'count': len(all_results),
            'model': MODEL_NAME
        })

    except Exception as e:
        logger.error(f'Batch reranking failed: {e}')
        return jsonify({'error': str(e)}), 500

@app.route('/embed/sparse', methods=['POST'])
@require_api_key
def embed_sparse():
    """
    Generate BM25 sparse vectors using FastEmbed

    Request:
    {
        "texts": ["text 1", "text 2", ...]
    }

    Response:
    {
        "embeddings": [
            {"indices": [1, 45, 892], "values": [0.5, 0.3, 0.8]},
            ...
        ],
        "count": 2,
        "model": "Qdrant/bm25"
    }
    """
    try:
        data = request.get_json()
        texts = data.get('texts', [])

        if not texts:
            return jsonify({'error': 'Texts are required'}), 400

        if len(texts) > 100:
            return jsonify({'error': 'Maximum 100 texts allowed'}), 400

        logger.info(f'Embedding {len(texts)} texts with BM25')

        # Batch process all texts at once for 2-5x performance improvement
        sparse_vecs = list(bm25_model.embed(texts))
        embeddings = [
            {
                'indices': vec.indices.tolist(),
                'values': vec.values.tolist()
            }
            for vec in sparse_vecs
        ]

        logger.info(f'Sparse embedding complete: {len(embeddings)} embeddings')

        return jsonify({
            'embeddings': embeddings,
            'count': len(embeddings),
            'model': FASTEMBED_MODEL
        })

    except Exception as e:
        logger.error(f'Sparse embedding failed: {e}')
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    logger.info(f'Starting reranker + FastEmbed service on port {port}')
    app.run(host='0.0.0.0', port=port, debug=False)
