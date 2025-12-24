#!/bin/bash

# Google Cloud Run Deployment Script
# This script deploys the meal planner app with environment variables from env.yaml

set -e  # Exit on any error

# Configuration
PROJECT_ID="mealplanner-468304"
SERVICE_NAME="meal-planner-public"
REGION="us-central1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}"

echo "🚀 Deploying Meal Planner to Google Cloud Run..."
echo "Project: ${PROJECT_ID}"
echo "Service: ${SERVICE_NAME}"
echo "Region: ${REGION}"
echo ""

# Deploy to Cloud Run with environment variables
echo "🌟 Deploying to Cloud Run..."
gcloud run deploy ${SERVICE_NAME} \
    --source . \
    --platform managed \
    --region ${REGION} \
    --allow-unauthenticated \
    --memory 1Gi \
    --cpu 1 \
    --min-instances 0 \
    --max-instances 10 \
    --timeout 300 \
    --port 8080 \
    --env-vars-file env.yaml \
    --set-secrets="GOOGLE_SHEETS_CREDENTIALS_JSON=google-sheets-creds:latest" \
    --set-secrets="SECRET_KEY=flask-secret-key:latest" \
    --project ${PROJECT_ID}

echo ""
echo "✅ Deployment complete!"
echo "🌐 Your app should be available at the URL shown above."