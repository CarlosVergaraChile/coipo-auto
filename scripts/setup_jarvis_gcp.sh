#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="lithe-catbird-498815-t0"
REGION="us-central1"
SERVICE="jarvis-backend"
SA_NAME="jarvis-deployer"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
REPO_URL="https://github.com/CarlosVergaraChile/coipo-auto.git"
BRANCH="${JARVIS_BRANCH:-feat/jarvis-v02-gemini-live}"

echo "=== JARVIS v0.2 · Instalador automático en Google Cloud ==="
gcloud config set project "$PROJECT_ID" >/dev/null

echo "[1/5] Habilitando APIs de Cloud Run, Cloud Build y Artifact Registry..."
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  iam.googleapis.com \
  --quiet

echo "[2/5] Configurando Service Account ($SA_NAME)..."
if ! gcloud iam service-accounts describe "$SA_EMAIL" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$SA_NAME" \
    --display-name="JARVIS Cloud Run Deployer" --quiet
fi

for ROLE in roles/run.admin roles/iam.serviceAccountUser roles/cloudbuild.builds.editor roles/artifactregistry.writer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="$ROLE" \
    --quiet >/dev/null
done

echo "[3/5] Solicitando clave de Gemini (no se mostrará en pantalla)..."
if [ -z "${GEMINI_API_KEY:-}" ]; then
  read -rsp "Pega tu GEMINI_API_KEY de AI Studio y presiona Enter: " GEMINI_API_KEY
  echo ""
fi
test -n "$GEMINI_API_KEY" || { echo "Error: GEMINI_API_KEY vacía."; exit 1; }

ACCESS_TOKEN="${JARVIS_ACCESS_TOKEN:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')}"
GH_LIVE_TOKEN="${JARVIS_GITHUB_TOKEN:-}"
if [ -z "$GH_LIVE_TOKEN" ] && command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  GH_LIVE_TOKEN="$(gh auth token || true)"
fi

echo "[4/5] Descargando código de JARVIS v0.2 ($BRANCH)..."
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT
git clone --depth 1 -b "$BRANCH" "$REPO_URL" "$WORKDIR/coipo-auto"
cd "$WORKDIR/coipo-auto"
cp Dockerfile.jarvis Dockerfile

ENV_FILE="$WORKDIR/cloudrun-env.yaml"
{
  echo "GEMINI_API_KEY: \"${GEMINI_API_KEY}\""
  echo "JARVIS_ACCESS_TOKEN: \"${ACCESS_TOKEN}\""
  if [ -n "$GH_LIVE_TOKEN" ]; then
    echo "JARVIS_GITHUB_TOKEN: \"${GH_LIVE_TOKEN}\""
  fi
} > "$ENV_FILE"

echo "[5/5] Desplegando $SERVICE en Cloud Run ($REGION)..."
gcloud run deploy "$SERVICE" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --source . \
  --allow-unauthenticated \
  --memory 256Mi \
  --cpu 1 \
  --max-instances 2 \
  --env-vars-file "$ENV_FILE" \
  --quiet

SERVICE_URL="$(gcloud run services describe "$SERVICE" --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"

echo ""
echo "=========================================="
echo "JARVIS v0.2 DESPLEGADO Y OPERATIVO"
echo "URL privada: ${SERVICE_URL}/jarvis/"
echo "Clave de acceso (guárdala): ${ACCESS_TOKEN}"
echo "=========================================="
curl -fsS "${SERVICE_URL}/health" && echo ""

if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  echo "Subiendo secretos a GitHub Actions (CarlosVergaraChile/coipo-auto)..."
  KEY_FILE="$WORKDIR/sa-key.json"
  gcloud iam service-accounts keys create "$KEY_FILE" --iam-account="$SA_EMAIL" --quiet
  gh secret set GCP_SA_KEY -R CarlosVergaraChile/coipo-auto < "$KEY_FILE"
  printf '%s' "$ACCESS_TOKEN" | gh secret set JARVIS_ACCESS_TOKEN -R CarlosVergaraChile/coipo-auto
  printf '%s' "$GEMINI_API_KEY" | gh secret set GEMINI_API_KEY -R CarlosVergaraChile/coipo-auto
  if [ -n "$GH_LIVE_TOKEN" ]; then
    printf '%s' "$GH_LIVE_TOKEN" | gh secret set JARVIS_GITHUB_TOKEN -R CarlosVergaraChile/coipo-auto
  fi
  echo "Secretos de GitHub actualizados automáticamente."
else
  echo "Nota: si luego quieres re-desplegar desde GitHub Actions, ejecuta 'gh auth login' y vuelve a correr este script."
fi
