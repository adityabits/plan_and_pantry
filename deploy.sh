#!/bin/bash

# Google Cloud Run Deployment Script
# This script deploys the meal planner app with environment variables from .env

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

# Check if .env file exists
if [ ! -f .env ]; then
    echo "❌ Error: .env file not found"
    echo "Please create a .env file with your environment variables"
    exit 1
fi

# Load environment variables from .env and build the env-vars string
# Note: Sensitive values like credentials should use Secret Manager instead
echo "📋 Loading environment variables from .env..."
ENV_VARS=""
while IFS='=' read -r key value; do
    # Skip empty lines and comments
    [[ -z "$key" || "$key" =~ ^#.*$ ]] && continue

    # Remove quotes from value if present
    value=$(echo "$value" | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//")

    # Skip sensitive variables that should use Secret Manager
    if [[ "$key" == "SECRET_KEY" ]] || [[ "$key" == "GOOGLE_SHEETS_CREDENTIALS_JSON" ]] || [[ "$key" == "FIREBASE_CREDENTIALS_JSON" ]]; then
        echo "⏭️  Skipping $key (should use Secret Manager)"
        continue
    fi

    # Add to ENV_VARS string
    if [ -z "$ENV_VARS" ]; then
        ENV_VARS="$key=$value"
    else
        ENV_VARS="$ENV_VARS,$key=$value"
    fi
done < .env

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
    --set-env-vars="$ENV_VARS" \
    --set-secrets="SECRET_KEY=flask-secret-key:latest" \
    --project ${PROJECT_ID}

echo ""
echo "✅ Deployment complete!"
echo "🌐 Your app should be available at the URL shown above."