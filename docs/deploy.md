# Putting the site online

The site is one Docker container: FastAPI serves the API and the built
Next.js pages. These steps deploy it to Google Cloud Run, which gives you a
public `https://….run.app` link and scales to zero when nobody is using it.

## Fastest path: Google Cloud Shell (nothing to install)

Open https://shell.cloud.google.com, signed in with the Google account you want
to host on, and run:

```bash
gcloud config set project YOUR_PROJECT_ID   # a project with billing enabled
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
git clone https://github.com/EMoon-03/Aviation-Safety-Explorer && cd Aviation-Safety-Explorer
deploy/fetch_data.sh
gcloud run deploy aviation-safety-explorer --source . --region us-east1 \
  --allow-unauthenticated --memory 2Gi --max-instances 2 --min-instances 0
```

`fetch_data.sh` downloads the database and model that the **Build data**
GitHub workflow publishes to the `data-latest` release. The deploy command
prints the public URL when it finishes. The sections below explain each part.

## 1. Get the real database

The public site should show real reports. Without a database, the container
falls back to synthetic demo data and shows a "demo data" banner.

**Easiest:** run the **Build data** workflow (Actions tab, then Run workflow;
it also runs monthly). It downloads the NTSB database, builds everything on
GitHub's servers, and publishes it as the `data-latest` release. Then:

```bash
deploy/fetch_data.sh   # puts avsafe.db and models/ in deploy/data
```

**By hand**, for example to add ASRS exports:

```bash
pip install -e ".[web,dev]"
scripts/export_ntsb.sh avall.mdb data/ntsb   # needs mdbtools
avsafe --db deploy/data/avsafe.db ingest ntsb data/ntsb
avsafe --db deploy/data/avsafe.db ingest asrs data/asrs/export_2023.csv   # one per ASRS file
avsafe --db deploy/data/avsafe.db stats
cd deploy/data && avsafe --db avsafe.db train && avsafe --db avsafe.db predict && cd ../..
```

`train` writes the model to `models/` in the current directory, which is why
it runs inside `deploy/data`.

## 2. Try the site locally

```bash
cd web && npm ci && npm run build && cd ..
AVSAFE_DB=deploy/data/avsafe.db AVSAFE_MODEL_DIR=deploy/data/models AVSAFE_WEB_DIR=web/out \
  uvicorn avsafe.api:app --port 8000
```

Open http://localhost:8000. API docs are at http://localhost:8000/api/docs.

For frontend work with hot reload, run the API with `AVSAFE_CORS=http://localhost:3000`,
then `NEXT_PUBLIC_API_BASE=http://localhost:8000 npm run dev` in `web/`.

Or test the real container: `docker build -t avsafe . && docker run -p 8080:8080 avsafe`.

## 3. Deploy to Cloud Run

One-time setup: install the gcloud CLI, sign in, and pick a project with
billing enabled.

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```

Deploy (Cloud Build builds the Dockerfile for you):

```bash
gcloud run deploy aviation-safety-explorer \
  --source . \
  --region us-east1 \
  --allow-unauthenticated \
  --memory 2Gi \
  --max-instances 2 \
  --min-instances 0
```

The command prints the public URL when it finishes.

- **Memory:** the search index lives in memory. Check the service's memory
  graph after the first real deploy and lower `--memory` if there's room.
- **Cost:** with scale to zero and a cap of 2 instances, a portfolio site
  usually stays within Cloud Run's free tier. Set a budget alert in the
  billing console anyway.
- **Cold starts:** the first request after an idle period rebuilds the search
  index, so it takes a few seconds. `--min-instances 1` removes that but
  costs money around the clock.

## 4. Updating the data

The Build data workflow refreshes the release monthly. To update the live
site, run `deploy/fetch_data.sh` and the deploy command again.

`gcloud run deploy --source .` uploads what `.gcloudignore` allows. That file
deliberately includes `deploy/data`; without it, gcloud would follow
`.gitignore`, skip the database, and the site would fall back to demo data.
