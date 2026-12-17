#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
for tool in kubectl python3; do command -v "$tool" >/dev/null || { echo "Missing $tool"; exit 1; }; done
for node in master worker1 worker2; do
  test "$(kubectl get node "$node" -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}')" = True || { echo "$node is not Ready"; exit 1; }
done
test "$(kubectl get pxc mysql-cluster -o jsonpath='{.status.state}')" = ready || { echo 'Wait for PXC ready'; exit 1; }
test "$(kubectl get deployment crud-backend -o jsonpath='{.spec.selector.matchLabels.app}')" = crud-backend
backup="backup-$(date +%Y%m%d-%H%M%S)"
mkdir -- "$backup"
kubectl get deployment crud-backend -o json > "$backup/backend-raw.json"
kubectl get service crud-backend-svc -o json > "$backup/service-raw.json"
python3 backup.py "$backup"
echo "Original settings saved in $PWD/$backup"

# Only worker2 is eligible during the initial placement. Updating node labels
# afterwards does not roll out or move the already-running Pod.
trap 'kubectl label node worker1 pet-demo/backend-slot=enabled --overwrite >/dev/null 2>&1 || true' EXIT
kubectl label node worker2 pet-demo/backend-slot=enabled --overwrite
kubectl label node worker1 pet-demo/backend-slot- --overwrite
kubectl apply -f backend-service.yaml
kubectl patch deployment crud-backend --type=merge --patch-file backend-patch.json
kubectl rollout status deployment/crud-backend --timeout=300s
test "$(kubectl get pods -l app=crud-backend --field-selector=status.phase=Running -o jsonpath='{.items[0].spec.nodeName}')" = worker2 || { echo 'Initial placement did not finish on worker2. Stop and inspect pods.'; exit 1; }
kubectl label node worker1 pet-demo/backend-slot=enabled --overwrite
trap - EXIT

dns_ip="$(kubectl -n kube-system get svc kube-dns -o jsonpath='{.spec.clusterIP}')"
test -n "$dns_ip"
python3 render-config.py "$dns_ip"
kubectl apply -f generated-config.json
kubectl apply -f frontend.yaml
kubectl rollout status deployment/pet-frontend --timeout=300s
kubectl exec deployment/pet-frontend -- wget -q -O - http://127.0.0.1/backend-health | python3 -c 'import json,sys; assert json.load(sys.stdin).get("db") is True, "Backend or DB is not available through frontend"'
# Switch the existing LoadBalancer/NodePort only after the frontend is Ready.
kubectl patch service crud-backend-svc --type=merge -p '{"spec":{"selector":{"app":"pet-frontend"},"ports":[{"name":"http","port":80,"targetPort":80,"nodePort":32122,"protocol":"TCP"}]}}'
kubectl get pods -l 'app in (crud-backend,pet-frontend)' -o wide
echo 'Ready. Open http://127.0.0.1:8080/ . Existing VIP and NAT rule are unchanged.'
echo "Rollback, if needed: bash rollback.sh '$backup'"
