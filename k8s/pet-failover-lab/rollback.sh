#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
backup="${1:?Usage: bash rollback.sh backup-YYYYMMDD-HHMMSS}"
test -f "$backup/backend.json" && test -f "$backup/service.json"
kubectl patch deployment crud-backend --type=json --patch-file "$backup/backend-restore-patch.json"
kubectl rollout status deployment/crud-backend --timeout=300s
kubectl patch service crud-backend-svc --type=json --patch-file "$backup/service-restore-patch.json"
kubectl scale deployment pet-frontend --replicas=0
echo 'Original backend and service settings restored. PXC and its data were not modified.'
