from fastapi import APIRouter

from app.api.routes import assistant, auth, criteria, health, memory, notifications, plan, projects, records, tasks, users

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(projects.router)
api_router.include_router(tasks.router)
api_router.include_router(notifications.router)
api_router.include_router(assistant.router)
api_router.include_router(criteria.router)
api_router.include_router(records.router)
api_router.include_router(memory.router)
api_router.include_router(plan.router)
