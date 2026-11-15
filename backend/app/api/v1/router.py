"""All version-1 endpoints, collected under the /api/v1 prefix (added in app/main.py).

A version prefix means a future /api/v2 can change things without breaking apps that use v1.
Each area lives in its own file in endpoints/ and is added here.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import analysis, auth, chat, contracts, dashboard, documents, health, reminders, reports, risks, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(analysis.router)  # before contracts: /contracts/compare, /contracts/search/…
api_router.include_router(contracts.router)
api_router.include_router(documents.router)
api_router.include_router(reminders.router)
api_router.include_router(risks.router)
api_router.include_router(dashboard.router)
api_router.include_router(users.router)
api_router.include_router(chat.router)
api_router.include_router(reports.router)
