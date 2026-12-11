#!/usr/bin/env bash
set -euo pipefail

RELEASE="webapp"
NAMESPACE="hc1kdw"
CHART_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/helm/webapp"

if ! command -v helm >/dev/null 2>&1; then
  echo "Error: helm is not installed" >&2
  exit 1
fi

if helm status "$RELEASE" --namespace "$NAMESPACE" >/dev/null 2>&1; then
  echo "Release $RELEASE already exists in namespace $NAMESPACE, upgrading"
  helm upgrade "$RELEASE" "$CHART_DIR" --namespace "$NAMESPACE" >/dev/null
else
  echo "Release $RELEASE not found in namespace $NAMESPACE, installing"
  helm install "$RELEASE" "$CHART_DIR" --namespace "$NAMESPACE" --create-namespace >/dev/null
fi

helm status "$RELEASE" --namespace "$NAMESPACE"
