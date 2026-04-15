from fastapi import FastAPI, Depends, HTTPException, status, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional
import json
import os
from dotenv import load_dotenv

from models import User, Generation, get_db, create_tables
from auth import hash_password, verify_password, create_access_token, get_current_user
from ai_generator import generate_gang_lore, generate_mission, generate_npc, generate_business, generate_script, convert_script
from stripe_handler import create_checkout_session, handle_webhook, PLAN_LIMITS

load_dotenv()

app = FastAPI(title="RP Forge API", version="1.0.0", docs_url="/docs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Restrict to your domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    create_tables()


# ─── Pydantic Schemas ─────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: str
    password: str

class LoginRequest(BaseModel):
    email: str
    password: str

class LoreRequest(BaseModel):
    name: str
    zone: str
    style: str
    tone: str

class MissionRequest(BaseModel):
    mission_type: str
    difficulty: str
    players: str
    setting: str

class NPCRequest(BaseModel):
    role: str
    personality: str
    backstory_depth: str

class BusinessRequest(BaseModel):
    business_type: str
    is_front: bool
    gang_name: Optional[str] = ""

class ScriptRequest(BaseModel):
    description: str
    framework: str                  # ESX | QBCore | Standalone
    features: Optional[str] = ""   # comma-separated hints

class ConvertRequest(BaseModel):
    code: str
    from_framework: str
    to_framework: str

class CheckoutRequest(BaseModel):
    plan: str
    success_url: str = "http://localhost:5500/dashboard.html?success=1"
    cancel_url: str = "http://localhost:5500/pricing.html"


# ─── Auth ─────────────────────────────────────────────────────────────────────

@app.post("/auth/register", tags=["auth"])
async def register(req: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    user = User(
        email=req.email,
        password_hash=hash_password(req.password),
        plan="free",
        generations_used=0,
        generations_limit=PLAN_LIMITS["free"],
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": user.id})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _user_dict(user),
    }


@app.post("/auth/login", tags=["auth"])
async def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({"sub": user.id})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _user_dict(user),
    }


@app.get("/auth/me", tags=["auth"])
async def get_me(current_user: User = Depends(get_current_user)):
    return _user_dict(current_user)


# ─── Generation Helper ────────────────────────────────────────────────────────

def _user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "plan": user.plan,
        "generations_used": user.generations_used,
        "generations_limit": user.generations_limit,
        "is_admin": user.is_admin,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _check_limit(user: User):
    if user.generations_used >= user.generations_limit:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "generation_limit_reached",
                "message": "You have reached your generation limit for this plan.",
                "used": user.generations_used,
                "limit": user.generations_limit,
                "plan": user.plan,
            },
        )


def _save_generation(db: Session, user: User, gen_type: str, input_params: dict, output: Optional[dict]) -> Generation:
    gen = Generation(
        user_id=user.id,
        type=gen_type,
        input_params=json.dumps(input_params),
        output=json.dumps(output) if output is not None else None,
    )
    db.add(gen)
    user.generations_used += 1
    db.commit()
    db.refresh(gen)
    return gen


# ─── Generators ───────────────────────────────────────────────────────────────

@app.post("/generate/lore", tags=["generate"])
async def gen_lore(
    req: LoreRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _check_limit(current_user)
    output: Optional[dict] = None
    try:
        output = await generate_gang_lore(req.name, req.zone, req.style, req.tone)
    except Exception as e:
        _save_generation(db, current_user, "lore", req.model_dump(), None)
        raise HTTPException(status_code=500, detail=f"AI generation failed: {e}")

    gen = _save_generation(db, current_user, "lore", req.model_dump(), output)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/mission", tags=["generate"])
async def gen_mission(
    req: MissionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _check_limit(current_user)
    output: Optional[dict] = None
    try:
        output = await generate_mission(req.mission_type, req.difficulty, req.players, req.setting)
    except Exception as e:
        _save_generation(db, current_user, "mission", req.model_dump(), None)
        raise HTTPException(status_code=500, detail=f"AI generation failed: {e}")

    gen = _save_generation(db, current_user, "mission", req.model_dump(), output)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/npc", tags=["generate"])
async def gen_npc(
    req: NPCRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _check_limit(current_user)
    output: Optional[dict] = None
    try:
        output = await generate_npc(req.role, req.personality, req.backstory_depth)
    except Exception as e:
        _save_generation(db, current_user, "npc", req.model_dump(), None)
        raise HTTPException(status_code=500, detail=f"AI generation failed: {e}")

    gen = _save_generation(db, current_user, "npc", req.model_dump(), output)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/business", tags=["generate"])
async def gen_business(
    req: BusinessRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _check_limit(current_user)
    output: Optional[dict] = None
    try:
        output = await generate_business(req.business_type, req.is_front, req.gang_name or "")
    except Exception as e:
        _save_generation(db, current_user, "business", req.model_dump(), None)
        raise HTTPException(status_code=500, detail=f"AI generation failed: {e}")

    gen = _save_generation(db, current_user, "business", req.model_dump(), output)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/script", tags=["generate"])
async def gen_script(
    req: ScriptRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _check_limit(current_user)
    output: Optional[dict] = None
    try:
        output = await generate_script(req.description, req.framework, req.features or "")
    except Exception as e:
        _save_generation(db, current_user, "script", req.model_dump(), None)
        raise HTTPException(status_code=500, detail=f"AI generation failed: {e}")

    gen = _save_generation(db, current_user, "script", req.model_dump(), output)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/convert", tags=["generate"])
async def gen_convert(
    req: ConvertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _check_limit(current_user)
    output: Optional[dict] = None
    try:
        output = await convert_script(req.code, req.from_framework, req.to_framework)
    except Exception as e:
        _save_generation(db, current_user, "convert", req.model_dump(), None)
        raise HTTPException(status_code=500, detail=f"AI generation failed: {e}")

    gen = _save_generation(db, current_user, "convert", req.model_dump(), output)
    return {"generation_id": gen.id, "result": output}


# ─── User Data ────────────────────────────────────────────────────────────────

@app.get("/user/generations", tags=["user"])
async def get_generations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gens = (
        db.query(Generation)
        .filter(Generation.user_id == current_user.id)
        .order_by(Generation.created_at.desc())
        .limit(10)
        .all()
    )
    return [
        {
            "id": g.id,
            "type": g.type,
            "input_params": json.loads(g.input_params),
            "output": json.loads(g.output) if g.output else None,
            "created_at": g.created_at.isoformat(),
        }
        for g in gens
    ]


@app.get("/user/plan", tags=["user"])
async def get_plan(current_user: User = Depends(get_current_user)):
    remaining = max(0, current_user.generations_limit - current_user.generations_used)
    return {
        "plan": current_user.plan,
        "generations_used": current_user.generations_used,
        "generations_limit": current_user.generations_limit,
        "remaining": remaining,
    }


# ─── Stripe ───────────────────────────────────────────────────────────────────

@app.post("/stripe/create-checkout", tags=["stripe"])
async def stripe_checkout(
    req: CheckoutRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        url = await create_checkout_session(
            plan=req.plan,
            user_email=current_user.email,
            user_id=current_user.id,
            success_url=req.success_url,
            cancel_url=req.cancel_url,
        )
        return {"checkout_url": url}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Stripe error: {e}")


@app.post("/stripe/webhook", tags=["stripe"])
async def stripe_webhook(
    request: Request,
    stripe_signature: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    payload = await request.body()
    try:
        event = await handle_webhook(payload, stripe_signature or "")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if event["type"] == "checkout.session.completed":
        session_obj = event["data"]["object"]
        meta = session_obj.get("metadata", {})
        user_id_str = meta.get("user_id")
        plan = meta.get("plan", "starter")

        if user_id_str:
            user = db.query(User).filter(User.id == int(user_id_str)).first()
            if user:
                user.plan = plan
                user.generations_limit = PLAN_LIMITS.get(plan, 20)
                user.stripe_customer_id = session_obj.get("customer")
                db.commit()

    return {"status": "ok"}


# ─── Admin ────────────────────────────────────────────────────────────────────

def _require_admin(current_user: User = Depends(get_current_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    return current_user


class SetPlanRequest(BaseModel):
    user_id: int
    plan: str

class ResetUsageRequest(BaseModel):
    user_id: int

class ToggleAdminRequest(BaseModel):
    user_id: int


@app.get("/admin/stats", tags=["admin"])
async def admin_stats(
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    from sqlalchemy import func
    from datetime import datetime, timedelta

    total_users = db.query(func.count(User.id)).scalar() or 0
    total_gens = db.query(func.count(Generation.id)).scalar() or 0
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_gens = db.query(func.count(Generation.id)).filter(Generation.created_at >= today).scalar() or 0
    failed_gens = db.query(func.count(Generation.id)).filter(Generation.output == None).scalar() or 0

    plan_counts = db.query(User.plan, func.count(User.id)).group_by(User.plan).all()
    type_counts = db.query(Generation.type, func.count(Generation.id)).group_by(Generation.type).all()

    return {
        "total_users": total_users,
        "total_generations": total_gens,
        "today_generations": today_gens,
        "failed_generations": failed_gens,
        "plan_breakdown": {plan: count for plan, count in plan_counts},
        "type_breakdown": {t: count for t, count in type_counts},
    }


@app.get("/admin/users", tags=["admin"])
async def admin_list_users(
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "plan": u.plan,
            "generations_used": u.generations_used,
            "generations_limit": u.generations_limit,
            "is_admin": u.is_admin,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@app.get("/admin/generations", tags=["admin"])
async def admin_generations(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    rows = (
        db.query(Generation, User)
        .join(User, Generation.user_id == User.id)
        .order_by(Generation.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        {
            "id": g.id,
            "user_id": g.user_id,
            "user_email": u.email,
            "type": g.type,
            "input_params": json.loads(g.input_params),
            "output": json.loads(g.output) if g.output else None,
            "created_at": g.created_at.isoformat(),
        }
        for g, u in rows
    ]


@app.post("/admin/set-plan", tags=["admin"])
async def admin_set_plan(
    req: SetPlanRequest,
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    if req.plan not in PLAN_LIMITS:
        raise HTTPException(status_code=400, detail=f"Unknown plan: {req.plan}")
    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.plan = req.plan
    user.generations_limit = PLAN_LIMITS[req.plan]
    db.commit()
    return {"ok": True, "user_id": user.id, "plan": user.plan, "limit": user.generations_limit}


@app.post("/admin/reset-usage", tags=["admin"])
async def admin_reset_usage(
    req: ResetUsageRequest,
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.generations_used = 0
    db.commit()
    return {"ok": True, "user_id": user.id}


@app.post("/admin/toggle-admin", tags=["admin"])
async def admin_toggle_admin(
    req: ToggleAdminRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin),
):
    if req.user_id == current_admin.id:
        raise HTTPException(status_code=400, detail="Cannot modify your own admin status")
    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_admin = not user.is_admin
    db.commit()
    return {"ok": True, "user_id": user.id, "is_admin": user.is_admin}


@app.delete("/admin/users/{user_id}", tags=["admin"])
async def admin_delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin),
):
    if user_id == current_admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    db.query(Generation).filter(Generation.user_id == user_id).delete()
    db.delete(user)
    db.commit()
    return {"ok": True}


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
