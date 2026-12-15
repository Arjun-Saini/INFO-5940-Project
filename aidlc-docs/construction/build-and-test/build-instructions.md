# Build Instructions

## Prerequisites

- **Build tools**: Docker with Compose, and [uv](https://docs.astral.sh/uv/) for development. uv installs Python 3.12 itself
- **Models**: Ollama, running on the laptop and not in Docker, with `qwen3:8b` and `llama3.2:3b`
- **System**: 16 GB of memory. About 8 GB of free disk space for the image (2.5 GB when built), plus 7 GB for the models
- **Settings**: `.env`, copied from `.env.example`. Set your own `POSTGRES_PASSWORD`, letters and digits only. Never commit `.env`

## Build steps

### 1. Models and settings

```bash
ollama pull qwen3:8b
ollama pull llama3.2:3b
cp .env.example .env
```

### 2. Build and start the app

```bash
docker compose up --build -d
```

The first build downloads the packages and the embedding model. Later builds take seconds when only code changed. The database keeps its data between builds.

### 3. Check it

```bash
curl http://localhost:8501/_stcore/health
docker compose logs app
```

- The first command prints `ok`.
- The log has one line "course data loaded: 76 courses and 454 sections for FA26".
- Open `http://localhost:8501`. The page shows "Courses for FA26".

### 4. Development environment

```bash
uv sync
uv run python -m app.embeddings
```

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| `uv sync` cannot find a package for your Mac | uv picked another Python, such as an Intel one from Anaconda. Use `uv sync --managed-python -p 3.12` |
| Chat answers say that the model cannot be reached | Ollama is not running, or a model is missing. Check with `ollama list` |
| The app cannot log in to the database | `.env` has another password than the one the database volume was made with. Put the old password back. Deleting the volume also fixes it, but erases every session and document |
