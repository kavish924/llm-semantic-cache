#!/bin/bash
# Pulls the chat + embedding models into the running Ollama container.
# Run this once after `docker-compose up -d` and before sending traffic.

set -e

OLLAMA_CONTAINER="llm-cache-ollama"
CHAT_MODEL="${OLLAMA_CHAT_MODEL:-gemini-embedding-001}"
EMBED_MODEL="${OLLAMA_EMBED_MODEL:-gemini-3.6-flash}"

echo "Pulling chat model: ${CHAT_MODEL}"
docker exec "${OLLAMA_CONTAINER}" ollama pull "${CHAT_MODEL}"

echo "Pulling embedding model: ${EMBED_MODEL}"
docker exec "${OLLAMA_CONTAINER}" ollama pull "${EMBED_MODEL}"

echo "Done. Models available:"
docker exec "${OLLAMA_CONTAINER}" ollama list
