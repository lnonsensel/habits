#!/usr/bin/env bash
# Encrypt .secrets into a SealedSecret manifest safe to commit to git.
# Requires: kubectl (pointing at the target cluster), kubeseal
#
# Usage:
#   ./scripts/seal-secrets.sh [--controller-namespace kube-system]

set -euo pipefail

SECRETS_FILE="${SECRETS_FILE:-.secrets}"
OUTPUT_FILE="${OUTPUT_FILE:-k8s/base/sealed-secret.yaml}"
NAMESPACE="${NAMESPACE:-habit-pet}"
SECRET_NAME="${SECRET_NAME:-habit-pet-secret}"
CONTROLLER_NS="${1:-kube-system}"

if [[ ! -f "$SECRETS_FILE" ]]; then
  echo "ERROR: $SECRETS_FILE not found. Copy .secrets.example → .secrets and fill in values."
  exit 1
fi

if ! command -v kubeseal &>/dev/null; then
  echo "ERROR: kubeseal not installed. Install from https://github.com/bitnami-labs/sealed-secrets/releases"
  exit 1
fi

echo "Reading secrets from $SECRETS_FILE ..."

# Build kubectl create secret args from key=value lines (skip comments and blanks)
LITERAL_ARGS=()
while IFS= read -r line || [[ -n "$line" ]]; do
  [[ "$line" =~ ^#.*$ || -z "$line" ]] && continue
  LITERAL_ARGS+=("--from-literal=$line")
done < "$SECRETS_FILE"

echo "Sealing ${#LITERAL_ARGS[@]} secret keys → $OUTPUT_FILE"

kubectl create secret generic "$SECRET_NAME" \
  --namespace "$NAMESPACE" \
  --dry-run=client \
  -o yaml \
  "${LITERAL_ARGS[@]}" \
| kubeseal \
    --controller-namespace "$CONTROLLER_NS" \
    --controller-name sealed-secrets-controller \
    --format yaml \
  > "$OUTPUT_FILE"

echo "Done. Commit $OUTPUT_FILE to git — it is safe to store in version control."
