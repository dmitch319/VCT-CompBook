"""Web API (FastAPI): reads the tables the pipeline fills and returns JSON to the frontend.

    uvicorn vct.api.app:create_app --factory --reload

Reads DATABASE_URL (and CORS_ORIGINS) from the environment or the repo's .env. The API
only reads; nothing here writes to the database or calls vlrggapi.
"""
