#!/bin/bash

# Meal Planner Docker Rebuild Script
# This script rebuilds and restarts the Docker containers

set -e  # Exit on error

echo "🛑 Stopping existing containers..."
docker-compose down

echo ""
echo "🔨 Building Docker image..."
docker-compose build --no-cache

echo ""
echo "🚀 Starting containers..."
docker-compose up -d

echo ""
echo "⏳ Waiting for container to be healthy..."
sleep 5

echo ""
echo "📊 Container status:"
docker-compose ps

echo ""
echo "📝 Recent logs:"
docker-compose logs --tail=20 meal-planner

echo ""
echo "✅ Done! Application is running at http://localhost:8080"
echo ""
echo "💡 Useful commands:"
echo "   - View logs: docker-compose logs -f meal-planner"
echo "   - Stop: docker-compose down"
echo "   - Restart: docker-compose restart"
