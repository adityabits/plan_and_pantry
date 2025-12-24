# Deployment Guide

This guide covers deploying the Meal Planner app to AWS, GCP, and other cloud platforms using Docker.

## 🐳 Local Docker Setup

### 1. Build and Run Locally

```bash
# Build the Docker image
docker build -t meal-planner .

# Run the container
docker run -p 5000:5000 --env-file .env meal-planner
```

### 2. Using Docker Compose (Recommended for Development)

```bash
# Start the application
docker-compose up -d

# View logs
docker-compose logs -f

# Stop the application
docker-compose down
```

## ☁️ AWS Deployment

### Option 1: AWS Elastic Beanstalk

1. **Install AWS CLI and EB CLI**:
```bash
pip install awseb-cli
```

2. **Initialize Elastic Beanstalk**:
```bash
eb init -p docker meal-planner
```

3. **Create environment variables**:
```bash
eb setenv GEMINI_API_KEY=your_key_here \
         SECRET_KEY=your_secret_key \
         RECIPE_SHEET_ID=your_sheet_id \
         GOOGLE_SHEETS_CREDENTIALS_PATH=/app/credentials.json
```

4. **Deploy**:
```bash
eb create production
eb deploy
```

### Option 2: AWS ECS (Fargate)

1. **Push image to ECR**:
```bash
# Create ECR repository
aws ecr create-repository --repository-name meal-planner

# Get login token
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-east-1.amazonaws.com

# Tag and push
docker tag meal-planner:latest <account-id>.dkr.ecr.us-east-1.amazonaws.com/meal-planner:latest
docker push <account-id>.dkr.ecr.us-east-1.amazonaws.com/meal-planner:latest
```

2. **Create ECS Task Definition** with environment variables
3. **Create ECS Service** with ALB for load balancing

### Option 3: AWS Lambda (with Container Support)

```bash
# Deploy using SAM or CDK with container image
aws lambda create-function \
  --function-name meal-planner \
  --code ImageUri=<account-id>.dkr.ecr.us-east-1.amazonaws.com/meal-planner:latest \
  --role arn:aws:iam::<account-id>:role/lambda-execution-role \
  --package-type Image
```

## 🌐 Google Cloud Platform Deployment

### Option 1: Google Cloud Run (Recommended)

1. **Enable Cloud Run API and build image**:
```bash
gcloud run deploy meal-planner \
  --source . \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars "GEMINI_API_KEY=your_key,SECRET_KEY=your_secret"
```

2. **With pre-built image**:
```bash
# Build and push to Google Container Registry
docker build -t gcr.io/your-project-id/meal-planner .
docker push gcr.io/your-project-id/meal-planner

# Deploy
gcloud run deploy meal-planner \
  --image gcr.io/your-project-id/meal-planner \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated
```

### Option 2: Google Kubernetes Engine (GKE)

1. **Create GKE cluster**:
```bash
gcloud container clusters create meal-planner-cluster \
  --zone us-central1-a \
  --num-nodes 2
```

2. **Deploy using Kubernetes manifests**:
```bash
kubectl apply -f k8s/
```

### Option 3: Google App Engine

Create `app.yaml`:
```yaml
runtime: custom
env: flex

automatic_scaling:
  min_num_instances: 1
  max_num_instances: 10

env_variables:
  GEMINI_API_KEY: "your_key_here"
  SECRET_KEY: "your_secret_key"
```

Deploy:
```bash
gcloud app deploy
```

## 🔧 Other Cloud Platforms

### Heroku

1. **Create `heroku.yml`**:
```yaml
build:
  docker:
    web: Dockerfile
```

2. **Deploy**:
```bash
heroku create meal-planner-app
heroku stack:set container
heroku config:set GEMINI_API_KEY=your_key
git push heroku main
```

### DigitalOcean App Platform

1. **Create `spec.yaml`**:
```yaml
name: meal-planner
services:
- name: web
  source_dir: /
  github:
    repo: your-username/meal-planner
    branch: main
  run_command: gunicorn --bind 0.0.0.0:8080 app:app
  environment_slug: python
  instance_count: 1
  instance_size_slug: basic-xxs
  envs:
  - key: GEMINI_API_KEY
    value: your_key_here
```

### Microsoft Azure Container Instances

```bash
az container create \
  --resource-group myResourceGroup \
  --name meal-planner \
  --image meal-planner:latest \
  --dns-name-label meal-planner-app \
  --ports 5000 \
  --environment-variables GEMINI_API_KEY=your_key
```

## 🔒 Security Considerations

### Environment Variables

Never commit sensitive data to Git. Always use:
- Environment variables for API keys
- Secret management services (AWS Secrets Manager, Google Secret Manager)
- Encrypted configuration files

### Google Sheets Credentials

For production deployments:

1. **Mount credentials as volume** (recommended):
```bash
# In Dockerfile
COPY credentials.json /app/credentials.json
```

2. **Use environment variable with JSON**:
```bash
# Set as environment variable
GOOGLE_SHEETS_CREDENTIALS_JSON='{"type":"service_account",...}'
```

3. **Use cloud IAM roles** (cloud-native):
- AWS: IAM roles for service accounts
- GCP: Workload Identity
- Azure: Managed Identity

### SSL/TLS

Always use HTTPS in production:
- AWS: Use ALB with SSL certificate
- GCP: Cloud Run provides HTTPS automatically
- Other platforms: Use reverse proxy (nginx) with Let's Encrypt

## 📊 Monitoring and Logging

### Health Checks

The app includes a health check endpoint that cloud platforms can use:
```bash
curl http://your-app-url/
```

### Logging

Configure structured logging for production:
```python
import logging
logging.basicConfig(level=logging.INFO)
```

### Metrics

Consider adding application metrics:
- Request count/latency
- AI API usage
- Error rates
- Google Sheets API calls

## 🚀 CI/CD Pipeline Example (GitHub Actions)

Create `.github/workflows/deploy.yml`:
```yaml
name: Deploy to Cloud Run

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v2
    
    - name: Setup Cloud SDK
      uses: google-github-actions/setup-gcloud@v0
      with:
        project_id: ${{ secrets.GCP_PROJECT }}
        service_account_key: ${{ secrets.GCP_SA_KEY }}
    
    - name: Deploy to Cloud Run
      run: |
        gcloud run deploy meal-planner \
          --source . \
          --platform managed \
          --region us-central1 \
          --allow-unauthenticated
```

## 💰 Cost Optimization

- Use serverless options (Cloud Run, Lambda) for variable traffic
- Set up auto-scaling with appropriate limits  
- Monitor AI API usage to control costs
- Use caching for Google Sheets data
- Implement request rate limiting

## 🔧 Troubleshooting

### Common Issues

1. **"Service not available" error**: Check environment variables
2. **Google Sheets access denied**: Verify service account permissions
3. **Session data lost**: Ensure persistent storage for sessions
4. **High memory usage**: Monitor AI model memory consumption

### Debug Commands

```bash
# Check container logs
docker logs meal-planner-container

# Connect to running container
docker exec -it meal-planner-container /bin/bash

# Test endpoints
curl -f http://localhost:5000/health
```