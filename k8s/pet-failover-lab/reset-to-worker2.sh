#!/usr/bin/env bash
set -euo pipefail
test "$(kubectl get node worker2 -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}')" = True || { echo 'worker2 must be Ready'; exit 1; }
test "$(kubectl get pxc mysql-cluster -o jsonpath='{.status.state}')" = ready || { echo 'Wait for PXC ready'; exit 1; }
trap 'kubectl label node worker1 pet-demo/backend-slot=enabled --overwrite >/dev/null 2>&1 || true' EXIT
kubectl label node worker2 pet-demo/backend-slot=enabled --overwrite
kubectl label node worker1 pet-demo/backend-slot- --overwrite
kubectl scale deployment crud-backend --replicas=1
kubectl rollout restart deployment/crud-backend
kubectl rollout status deployment/crud-backend --timeout=300s
kubectl label node worker1 pet-demo/backend-slot=enabled --overwrite
trap - EXIT
kubectl get pods -l app=crud-backend -o wide
