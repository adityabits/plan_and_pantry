#!/bin/bash

# Quick Docker restart script (uses cache, picks up code changes)

set -e

echo "🔄 Restarting Docker containers..."
docker-compose down
docker-compose up --build -d

echo ""
echo "⏳ Waiting for container..."
sleep 3

echo ""
echo "📊 Status:"
docker-compose ps

echo ""
echo "📝 Recent logs:"
docker-compose logs --tail=15 meal-planner

echo ""
echo "✅ Running at http://localhost:8080"
