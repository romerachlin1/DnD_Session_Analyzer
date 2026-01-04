# DnD Session Analyzer

An Event-Driven AI Microservices System for Dungeon Masters.

The DnD Session Analyzer is an automated pipeline that takes raw video or audio recordings of Dungeons & Dragons sessions and converts them into actionable insights for the Dungeon Master. It uses AI to transcribe speech, identify speakers (DM vs. Players), analyze emotional sentiment per scene, and generate specific recommendations for future sessions.

## Architecture

The system follows a fully decoupled, event-driven microservices architecture running on Docker.

The Pipeline Flow:

1. Ingest: The user uploads a file via the CLI. The system calculates a SHA-256 hash to prevent duplicate processing.

2. Routing: Video files (.mp4) are routed to the Converter Service to extract audio using FFmpeg. Audio files (.mp3) are routed directly to the Transcription Service, skipping conversion.

3. Transcribe: The Transcription Service sends audio to AssemblyAI for speaker diarization to identify who spoke when.

4. Analyze: The Analysis Service checks Redis for cached results. If new, it sends the transcript to OpenAI to generate a session summary, scene breakdown, and DM advice.

5. Store: Structured insights are saved to PostgreSQL. Raw files remain in MinIO.

6. Report: The user views formatted text reports via the Reporting Service API.

## Prerequisites

- Docker Desktop (must be running)
- Python 3.9 or higher (for the local CLI client)
- API Keys:
  - OpenAI API Key (https://platform.openai.com/)
  - AssemblyAI API Key (https://www.assemblyai.com/)
  - Datadog API Key (https://www.datadoghq.com/) for monitoring

## Installation and Setup

### Step 1: Clone the Repository

```bash
git clone https://github.com/YourUsername/DnDSessionAnalyzer.git
cd DnDSessionAnalyzer
```

### Step 2: Configure Environment Variables

Create a .env file in the root directory and fill in your API keys:

```
# Observability
DD_API_KEY=your_datadog_key
DD_SITE=us5.datadoghq.com

# AI Services
ASSEMBLYAI_KEY=your_assemblyai_key
OPENAI_API_KEY=your_openai_key

# Infrastructure Defaults
POSTGRES_USER=user
POSTGRES_PASSWORD=password
POSTGRES_DB=dnd_db
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=minioadmin
```

### Step 3: Start the System

Build and run all Docker containers. This will spin up 10 containers (5 services plus infrastructure).

```bash
docker compose up -d --build
```

Wait approximately 30-60 seconds for all services to initialize.

### Step 4: Verify Everything is Running

All dependencies are automatically installed inside the Docker containers during the build process. No additional pip install is needed on your host machine.

## How to Use

### Running the CLI

Start the command-line interface to interact with the system:

```bash
python client.py
```

You will see the main menu:

```
==================================================
      D&D SESSION ANALYZER - CLI
==================================================
1. Upload New Session
2. List All Sessions
3. View Detailed Report
4. Delete Session
q. Quit
```

### Features

Upload New Session: Drag and drop an .mp4 or .mp3 file into the terminal. The system handles the rest asynchronously. The file is processed through the pipeline and results are stored once complete.

List All Sessions: View a table of all analyzed sessions, their processing status, and upload dates in UTC. This gives you a quick overview of what has been processed.

View Detailed Report: Enter a Session ID to see a formatted text report containing a scene-by-scene summary with player sentiment (Tension, Humor, Boredom) and DM recommendations for how to tailor the next session based on player engagement.

Delete Session: Performs a hard delete that removes the database record and wipes all associated files from MinIO storage.

## Resetting the System

If you want to clear all data (database, files, and cache) and start fresh:

```bash
# Stop containers and delete volumes
docker compose down -v

# Rebuild and start fresh
docker compose up -d --build
```

## Project Structure

```
DnDSessionAnalyzer/
├── client.py                # User CLI Application
├── docker-compose.yml       # Docker Architecture Definition
├── Dockerfile               # Master Image Builder
├── requirements.txt         # Python Dependencies (for Docker)
├── .env                     # Secrets (Not committed)
│
├── common/                  # Shared Library Code
│   ├── db_manager.py        # Postgres Connection Logic
│   ├── logger.py            # JSON Logging for Datadog
│   ├── minio_client.py      # MinIO Wrapper
│   ├── rabbit_client.py     # RabbitMQ Wrapper
│   └── video_schema.py      # Database Models (SQLAlchemy)
│
└── services/                # Microservices Source Code
    ├── analysis_service.py       # Text to Insights (OpenAI and Redis)
    ├── converter_service.py      # Video to Audio (FFmpeg)
    ├── reporting_service.py      # API and Reporting (Port 8001)
    ├── transcription_service.py  # Audio to Text (AssemblyAI)
    └── upload_service.py         # Ingest and Routing (Port 8000)
```

## Technology Stack

- Language: Python 3.9 (Slim)
- API Framework: FastAPI
- Messaging: RabbitMQ (Pika)
- Storage: MinIO (S3 Compatible)
- Database: PostgreSQL (SQLAlchemy)
- Caching: Redis
- AI Models: OpenAI (GPT-4o-mini and GPT-5-mini) and AssemblyAI (Speech-to-Text with Speaker Diarization)
- Processing: MoviePy (FFmpeg)
- Observability: Datadog Agent
- Containerization: Docker with Python 3.9-slim base image

## How It Works Under the Hood

The Dockerfile builds a single Python 3.9-slim image that contains all service code and dependencies. It installs FFmpeg for video-to-audio conversion and copies both the common shared library code and all microservices into the container. Docker Compose then orchestrates multiple instances of this image as separate services, each configured to run a specific service module (converter, transcription, analysis, reporting, or upload).