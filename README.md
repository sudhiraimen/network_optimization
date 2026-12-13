# Supply Chain Network Optimizer

A Streamlit app that picks which distribution centers (DCs) to open and how product should flow
from 4 plants through 10 candidate DCs to 40 customers at the lowest annual cost.
All data is fictional.

## Run it locally

    pip install -r requirements.txt
    streamlit run app.py

## Deploy to Render

1. Create an empty GitHub repository.
2. From this folder:

       git init && git add . && git commit -m "Network optimizer"
       git branch -M main
       git remote add origin https://github.com/YOUR-USER/YOUR-REPO.git
       git push -u origin main

3. In Render choose **New > Blueprint**, connect the repository and apply. `render.yaml` supplies
   the build command, start command and health check.

Manual alternative: **New > Web Service**, Python runtime, build command
`pip install -r requirements.txt`, start command
`streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true`.

The free plan sleeps after 15 minutes without traffic, so the next visit is slow to load.
Saved scenarios live in the browser session and are lost on reload.

## The model

Mixed-integer linear program (PuLP + HiGHS).

- **Decides:** which DCs to open, plant-to-DC volume, DC-to-customer volume.
- **Minimizes:** DC fixed cost + production + inbound freight + handling + outbound freight
  + penalty for unserved demand.
- **Subject to:** plant and DC capacity, flow balance at each DC, demand, maximum number of DCs,
  longest delivery distance, forced open/closed DCs and optional single sourcing.

Distances are straight-line miles x 1.2 to approximate road miles.

## Use your own data

Edit the three tables in `data.py`, keeping the column names. City names must be unique
within each table. The map is limited to the United States.

## Tests

    pip install -r requirements-dev.txt
    pytest
