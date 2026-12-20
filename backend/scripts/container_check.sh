#!/usr/bin/env bash
# Run against an isolated, temporary named volume and the bundled public PDF.
set -euo pipefail
image=${1:-policypilot-api}
volume=$(docker volume create)
cleanup() {
  if [[ -n "${container:-}" ]]; then docker rm -f "$container" >/dev/null; fi
  docker volume rm "$volume" >/dev/null
}
trap cleanup EXIT

start_backend() {
  container=$(docker run -d -e ENVIRONMENT=development -e LOCAL_DEMO=true -v "$volume:/var/data/policypilot" \
    -e DATA_DIRECTORY=/var/data/policypilot \
    -e UPLOAD_DIRECTORY=/var/data/policypilot/uploads \
    -e CHROMA_PERSIST_DIRECTORY=/var/data/policypilot/chroma "$image")
  for attempt in {1..30}; do
    if docker exec "$container" python -c 'import urllib.request; print(urllib.request.urlopen("http://localhost:8000/api/ready", timeout=15).read())' 2>/dev/null; then
      return 0
    fi
    sleep 2
  done
  docker logs "$container"
  return 1
}

start_backend
docker exec "$container" python -c 'import httpx; httpx.post("http://localhost:8000/api/documents/NIST.AI.100-1/index?strategy=section_aware", timeout=120).raise_for_status()'
docker rm -f "$container" >/dev/null
container=""
start_backend
docker exec -i "$container" python - http://localhost:8000/api < "$(dirname "$0")/check_nist.py"
