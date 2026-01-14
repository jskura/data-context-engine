# Knowledge Graph Explorer - Deployment Guide

This guide covers deploying the Knowledge Graph Explorer platform in various environments.

---

## Table of Contents

1. [Quick Start (Local Development)](#quick-start-local-development)
2. [Production Deployment](#production-deployment)
3. [Environment Configuration](#environment-configuration)
4. [Health Checks](#health-checks)
5. [Troubleshooting](#troubleshooting)
6. [Deployment Checklist](#deployment-checklist)

---

## Quick Start (Local Development)

### Prerequisites

- Docker and Docker Compose
- Python 3.11+
- Git

### Steps

```bash
# 1. Clone the repository
git clone https://github.com/your-org/ContextEngine.git
cd ContextEngine

# 2. Start infrastructure (Neo4j + Redis)
docker-compose up -d neo4j redis

# 3. Wait for Neo4j to be healthy (30-60 seconds)
docker-compose logs -f neo4j

# 4. Install Python dependencies
pip install -r requirements.txt

# 5. Start the API server
python -m uvicorn knowledge_extraction.api.main:app --reload

# 6. Start the demo browser (optional)
cd browser && python serve.py
```

### Access Points

| Service | URL |
|---------|-----|
| API | http://localhost:8000 |
| API Docs | http://localhost:8000/api/docs |
| Demo Browser | http://localhost:3000 |
| Neo4j Browser | http://localhost:7474 |

---

## Production Deployment

### Using Docker Compose

```bash
# Start all services
docker-compose up -d

# With demo browser
docker-compose --profile demo up -d

# Check status
docker-compose ps
```

### Using Kubernetes

A Helm chart is available for Kubernetes deployment:

```bash
# Install the chart
helm install knowledge-graph ./charts/knowledge-graph \
  --namespace knowledge-graph \
  --create-namespace \
  --set neo4j.password=your-secure-password \
  --set redis.password=your-redis-password
```

### Cloud Deployment Options

#### Google Cloud Platform (GCP)

1. **Neo4j:** Use Neo4j Aura (managed) or deploy on GKE
2. **Redis:** Use Cloud Memorystore
3. **API:** Deploy on Cloud Run or GKE

```bash
# Deploy to Cloud Run
gcloud run deploy knowledge-graph-api \
  --image gcr.io/your-project/knowledge-graph-api:latest \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars "NEO4J_URI=bolt://your-neo4j:7687"
```

#### AWS

1. **Neo4j:** Use Neptune or self-managed on EKS
2. **Redis:** Use ElastiCache
3. **API:** Deploy on ECS or EKS

---

## Environment Configuration

### Required Environment Variables

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `NEO4J_URI` | Neo4j Bolt connection URI | `bolt://localhost:7687` | Yes |
| `NEO4J_USER` | Neo4j username | `neo4j` | Yes |
| `NEO4J_PASSWORD` | Neo4j password | - | Yes |
| `NEO4J_DATABASE` | Neo4j database name | `neo4j` | No |

### Optional Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `REDIS_URL` | Redis connection URL | `redis://localhost:6379/0` |
| `API_HOST` | API bind host | `0.0.0.0` |
| `API_PORT` | API port | `8000` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `CORS_ORIGINS` | Allowed CORS origins | `["*"]` |

### Configuration File

Create a `.env` file:

```bash
# Neo4j Configuration
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-secure-password
NEO4J_DATABASE=neo4j

# Redis Configuration
REDIS_URL=redis://localhost:6379/0

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
LOG_LEVEL=INFO

# CORS Configuration
CORS_ORIGINS=["http://localhost:3000","https://your-domain.com"]

# Feature Flags
ENABLE_SIMILARITY_CACHE=true
ENABLE_CONTEXT_CACHE=true
```

### Example `.env.example`

```bash
# Copy this to .env and fill in values
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=CHANGE_ME
NEO4J_DATABASE=neo4j
REDIS_URL=redis://localhost:6379/0
LOG_LEVEL=INFO
```

---

## Health Checks

### API Health Endpoints

```bash
# Basic health check
curl http://localhost:8000/api/v1/health/

# Detailed health with component status
curl http://localhost:8000/api/v1/health/detailed
```

### Expected Response

```json
{
  "status": "healthy",
  "components": {
    "neo4j": "connected",
    "redis": "connected"
  },
  "version": "0.1.0",
  "timestamp": "2026-01-11T10:30:00Z"
}
```

### Docker Health Checks

```bash
# Check container health status
docker-compose ps

# View health check logs
docker inspect --format='{{json .State.Health}}' knowledge-graph-api | jq
```

---

## Troubleshooting

### Common Issues

#### Neo4j Connection Failed

```bash
# Check Neo4j is running
docker-compose logs neo4j

# Verify connection
cypher-shell -u neo4j -p your-password "RETURN 1"

# Check URI format
# Correct: bolt://localhost:7687
# Wrong: http://localhost:7474
```

#### Redis Connection Failed

```bash
# Check Redis is running
docker-compose logs redis

# Test connection
redis-cli ping
```

#### API Returns 500 Errors

```bash
# Check API logs
docker-compose logs api

# Enable debug logging
LOG_LEVEL=DEBUG python -m uvicorn knowledge_extraction.api.main:app
```

#### Slow Performance

1. **Check Neo4j memory:**
   ```bash
   docker stats knowledge-graph-neo4j
   ```

2. **Increase heap size:**
   ```yaml
   environment:
     - NEO4J_dbms_memory_heap_max__size=4G
   ```

3. **Add indexes:**
   ```cypher
   CREATE INDEX entity_id_index FOR (n:Entity) ON (n.canonical_id);
   CREATE INDEX entity_type_index FOR (n:Entity) ON (n.entity_type);
   ```

---

## Deployment Checklist

### Pre-Deployment

- [ ] All tests passing locally
- [ ] Environment variables configured
- [ ] Database migrations applied (if any)
- [ ] Neo4j indexes created
- [ ] Redis configured (if using distributed cache)
- [ ] CORS origins configured for production domains
- [ ] SSL/TLS certificates ready (production)
- [ ] Secrets stored securely (not in code)

### Deployment

- [ ] Build Docker images
- [ ] Push to container registry
- [ ] Update infrastructure (Terraform/Pulumi)
- [ ] Deploy Neo4j (or verify managed instance)
- [ ] Deploy Redis (or verify managed instance)
- [ ] Deploy API service
- [ ] Configure load balancer (if applicable)
- [ ] Configure DNS (if applicable)

### Post-Deployment

- [ ] Verify health endpoints
- [ ] Run smoke tests
- [ ] Check logs for errors
- [ ] Verify data extraction working
- [ ] Test demo pages
- [ ] Monitor performance metrics
- [ ] Set up alerting

### Rollback Plan

```bash
# Quick rollback to previous version
docker-compose down
docker-compose -f docker-compose.previous.yml up -d

# Or with Kubernetes
kubectl rollout undo deployment/knowledge-graph-api
```

---

## Scaling Considerations

### Horizontal Scaling

1. **API:** Stateless, can run multiple instances behind load balancer
2. **Neo4j:** Use read replicas for heavy read workloads
3. **Redis:** Use Redis Cluster for distributed caching

### Vertical Scaling

```yaml
# docker-compose.yml
neo4j:
  environment:
    - NEO4J_dbms_memory_pagecache_size=4G
    - NEO4J_dbms_memory_heap_max__size=8G
  deploy:
    resources:
      limits:
        memory: 16G
```

### Caching Strategy

1. **Entity data:** Cache for 1 hour
2. **Similarity scores:** Cache for 30 minutes
3. **Statistics:** Cache for 5 minutes
4. **Graph samples:** Cache for 10 minutes

---

## Monitoring

### Recommended Metrics

- API response times (P50, P95, P99)
- Error rates by endpoint
- Neo4j query times
- Cache hit rates
- Active connections

### Logging

```python
# Structured logging format
{
  "timestamp": "2026-01-11T10:30:00Z",
  "level": "INFO",
  "request_id": "abc-123",
  "method": "GET",
  "path": "/api/v1/entities",
  "status_code": 200,
  "duration_ms": 45
}
```

### Alerting Thresholds

| Metric | Warning | Critical |
|--------|---------|----------|
| API P95 latency | > 500ms | > 1000ms |
| Error rate | > 1% | > 5% |
| Neo4j CPU | > 70% | > 90% |
| Cache hit rate | < 80% | < 50% |

---

*Last updated: 2026-01-11*
