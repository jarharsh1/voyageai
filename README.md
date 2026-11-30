# VoyageAI

VoyageAI is a multi-agent travel planner. Enter a trip request in plain language to get flight information, hotel suggestions, a day-by-day itinerary, an estimated budget, and recommendations.

## Production deployment

VoyageAI is hosted on Render. [Open the live application](https://voyageai-18i5.onrender.com/) or [check the API health endpoint](https://voyageai-18i5.onrender.com/health).

## Tech stack

| Area | Libraries and services |
| --- | --- |
| API and templates | ![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-00695C?logo=fastapi&logoColor=white) ![Pydantic](https://img.shields.io/badge/Pydantic-C92453?logo=pydantic&logoColor=white) ![Jinja2](https://img.shields.io/badge/Jinja2-A52A2A?logo=jinja&logoColor=white) <img src="https://raw.githubusercontent.com/Kludex/uvicorn/main/docs/uvicorn.png" alt="" height="20"> Uvicorn |
| Agent workflow | ![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?logo=langgraph&logoColor=white) ![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?logo=langchain&logoColor=white) <a href="https://groq.com"><img src="https://console.groq.com/powered-by-groq-light.svg" alt="Powered by Groq" height="20"></a> |
| Checkpoint storage | ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-336791?logo=postgresql&logoColor=white) via Psycopg |
| Travel data | [Tavily](https://docs.tavily.com/) for hotel search and [AviationStack](https://aviationstack.com/) for flight data |
| Browser interface | ![JavaScript](https://img.shields.io/badge/JavaScript-323330?logo=javascript&logoColor=F7DF1E) with [Marked](https://marked.js.org/) and [html2pdf.js](https://github.com/eKoopmans/html2pdf.js) |
| Container | ![Docker](https://img.shields.io/badge/Docker-1D63ED?logo=docker&logoColor=white) |

## What the app does

- **Flight lookup** resolves city names, country names and aliases, airport names, and IATA codes. It supports complete routes, departure-only and arrival-only searches, and global flight listings. AviationStack supplies flight status and schedule details, including terminals, gates, and delays when available.
- **Hotel discovery** uses Tavily to search the web with the trip request and returns up to five results with snippets and source URLs.
- **Itinerary planning** uses Groq's `openai/gpt-oss-120b` model to draft a plan from the request, flight results, and hotel results, then format the final response.
- **Web interface** provides quick prompts for Japan, Dubai, Thailand, and global flights. Select **Generate Plan** or press **Ctrl+Enter** to submit. You can copy the generated plan or download it as `ai-travel-plan.pdf`.
- **Thread persistence** uses PostgreSQL to store LangGraph checkpoints. The browser stores the latest thread ID and sends it with subsequent requests. Each plan is generated from the current prompt, so include any trip details you want carried into a follow-up.

Flight lookups use route filters and return flight status and schedule data. The app does not filter these results by requested travel date, retrieve ticket fares or hotel inventory, or make reservations. Budget figures are estimates.

## Agent workflow

```mermaid
flowchart TD
    request["Browser sends the travel prompt and optional thread ID"]
    api["FastAPI receives POST /api/travel"]
    valid{"Is the prompt empty after trimming?"}
    error["Return HTTP 400"]
    thread["Reuse the supplied thread ID or generate a new one"]

    subgraph travel_workflow["LangGraph workflow"]
        flight["Flight agent resolves airports and looks up flights with AviationStack"]
        hotel["Hotel agent searches the web with Tavily using the travel prompt"]
        itinerary["Itinerary agent uses Groq to combine the prompt, flights, and hotels"]
        final["Final response agent uses Groq to format the full travel plan"]

        flight --> hotel --> itinerary --> final
    end

    database[("PostgreSQL stores checkpoints by thread ID")]
    response["FastAPI returns the plan, tool results, and thread ID"]
    browser["Browser displays the plan, saves the thread ID, and offers copy and PDF export"]

    request --> api --> valid
    valid -->|Yes| error
    valid -->|No| thread --> flight
    travel_workflow -.-> database
    final --> response --> browser
```

## Run locally

From the project directory in PowerShell, create a Python 3.13 virtual environment and install the dependencies.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create a `.env` file in the project root with your credentials. A hosted PostgreSQL instance such as Render or a local PostgreSQL database can be used.

```dotenv
DATABASE_URL=postgresql://username:password@hostname:5432/database?sslmode=require
GROQ_API_KEY=your_groq_api_key
TAVILY_API_KEY=your_tavily_api_key
AVIATIONSTACK_API_KEY=your_aviationstack_api_key
DEFAULT_ORIGIN_IATA=RUH
```

| Variable | Used for |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection for LangGraph checkpoints. The app initializes the checkpoint tables at startup, so the database user needs permission to create them. The app adds `sslmode=require` if the URL omits it. |
| `GROQ_API_KEY` | Groq access for itinerary generation and final response formatting. |
| `TAVILY_API_KEY` | Tavily access for hotel web searches. |
| `AVIATIONSTACK_API_KEY` | AviationStack access for flight lookup. Without it, the flight step returns a missing-key message. |
| `DEFAULT_ORIGIN_IATA` | Optional fallback origin when a single location is inferred as the destination. Defaults to `RUH` (Riyadh). |

Start the development server.

```powershell
.\.venv\Scripts\python.exe app.py
```

Open [VoyageAI](http://127.0.0.1:8000/). The browser loads Marked and html2pdf.js from CDNs for Markdown rendering and PDF export.

Try a request such as:

> Plan a 5-day trip from Riyadh to Dubai with flights, budget hotels, and sightseeing for two adults.

## Run with Docker

Start Docker and create the `.env` file shown in [Run locally](#run-locally). Use a PostgreSQL address reachable from the container. For PostgreSQL running on the host with Docker Desktop, use `host.docker.internal` as the hostname in `DATABASE_URL`. [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/#i-want-to-connect-from-a-container-to-a-service-on-the-host)

From the repository root, build the image and start the container.

```powershell
docker build -t voyageai .
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 voyageai
```

Open [VoyageAI](http://127.0.0.1:8000/). The image uses Python 3.11 and starts Uvicorn on container port 8000. Docker passes credentials at startup via `--env-file`, and `.dockerignore` excludes local `.env` files from the build context.

## API

Interactive API documentation is available at [`/docs`](http://127.0.0.1:8000/docs) while the server is running.

| Endpoint | Purpose |
| --- | --- |
| `GET /` | Serves the VoyageAI web interface. |
| `POST /api/travel` | Generates a plan from a required `message` string and an optional `thread_id` string. |
| `GET /health` | Confirms the FastAPI server is responding. |

```json
{
  "message": "Plan a 5-day trip from Riyadh to Dubai with budget hotels.",
  "thread_id": null
}
```

A successful response includes `success`, `thread_id`, `answer`, `flight_results`, `hotel_results`, `itinerary`, and `llm_calls`. Pass the returned `thread_id` to reuse the same checkpoint thread. The `llm_calls` field counts each workflow stage, including the two search stages.

## Project structure

| Path | Purpose |
| --- | --- |
| [app.py](app.py) | FastAPI routes, template rendering, and local Uvicorn entry point. |
| [backend.py](backend.py) | LangGraph workflow, Groq model, and PostgreSQL checkpoint setup. |
| [tools/flight_tool.py](tools/flight_tool.py) | Route parsing, airport resolution, and AviationStack flight lookup. |
| [tools/tavily_tool.py](tools/tavily_tool.py) | Tavily search and result formatting. |
| [data/](data/) | City-to-airport mappings, country aliases, and preferred country airports. |
| [templates/index.html](templates/index.html) and [static/](static/) | Browser interface, styling, API requests, and PDF export. |
| [Dockerfile](Dockerfile) and [.dockerignore](.dockerignore) | Container image definition and build context exclusions. |
| [test.py](test.py) | Interactive terminal demo. It uses the same backend configuration and requires `rich`. |
