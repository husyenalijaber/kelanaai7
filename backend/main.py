from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.database import get_db, engine
from db import models
from services.trip_service import calculate_daily_budget, get_trip_category
from services.bedrock_service import generate_travel_recommendation

# Create tables on startup
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="KelanaAI", description="Smart Travel Planner API", version="0.5.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# ── Schemas ───────────────────────────────────────────────────────────────────
class TripRequest(BaseModel):
    destination: str
    days: int
    budget: float

class TripUpdateRequest(BaseModel):
    budget: float


# ── Basic Endpoints ───────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"message": "Welcome to KelanaAI"}


@app.get("/health")
def health():
    return {"status": "OK"}


# ── List Endpoints ────────────────────────────────────────────────────────────
@app.get("/api/v1/recommendations")
def get_recommendations():
    return ["Tokyo Tower", "Mount Fuji", "Shibuya"]


@app.get("/api/v1/transportations")
def get_transportations():
    return ["Bus", "Train", "Flight"]


# ── CRUD Endpoints ────────────────────────────────────────────────────────────
@app.post("/api/v1/trips", status_code=201)
def create_trip(trip: TripRequest, db: Session = Depends(get_db)):
    daily_budget = calculate_daily_budget(trip.budget, trip.days)
    category     = get_trip_category(trip.budget)

    db_trip = models.Trip(
        destination  = trip.destination,
        days         = trip.days,
        budget       = trip.budget,
        daily_budget = daily_budget,
        category     = category,
    )
    db.add(db_trip)
    db.commit()
    db.refresh(db_trip)

    return {
        "id":           db_trip.id,
        "destination":  db_trip.destination,
        "days":         db_trip.days,
        "budget":       db_trip.budget,
        "daily_budget": db_trip.daily_budget,
        "category":     db_trip.category,
    }


@app.get("/api/v1/trips")
def get_all_trips(db: Session = Depends(get_db)):
    return db.query(models.Trip).all()


@app.get("/api/v1/trips/{id}")
def get_trip(id: int, db: Session = Depends(get_db)):
    trip = db.query(models.Trip).filter(models.Trip.id == id).first()
    if not trip:
        raise HTTPException(status_code=404, detail=f"Trip with id {id} not found")
    return trip


@app.put("/api/v1/trips/{id}")
def update_trip(id: int, payload: TripUpdateRequest, db: Session = Depends(get_db)):
    trip = db.query(models.Trip).filter(models.Trip.id == id).first()
    if not trip:
        raise HTTPException(status_code=404, detail=f"Trip with id {id} not found")

    trip.budget       = payload.budget
    trip.daily_budget = calculate_daily_budget(payload.budget, trip.days)
    trip.category     = get_trip_category(payload.budget)

    db.commit()
    db.refresh(trip)

    return {
        "id":           trip.id,
        "destination":  trip.destination,
        "days":         trip.days,
        "budget":       trip.budget,
        "daily_budget": trip.daily_budget,
        "category":     trip.category,
    }


@app.delete("/api/v1/trips/{id}")
def delete_trip(id: int, db: Session = Depends(get_db)):
    trip = db.query(models.Trip).filter(models.Trip.id == id).first()
    if not trip:
        raise HTTPException(status_code=404, detail=f"Trip with id {id} not found")

    db.delete(trip)
    db.commit()
    return {"message": f"Trip with id {id} has been deleted"}


# ── AI Endpoint ───────────────────────────────────────────────────────────────
@app.post("/api/v1/trips/{id}/generate")
def generate_recommendation(id: int, db: Session = Depends(get_db)):
    trip = db.query(models.Trip).filter(models.Trip.id == id).first()
    if not trip:
        raise HTTPException(status_code=404, detail=f"Trip with id {id} not found")

    # Call Amazon Bedrock
    recommendation = generate_travel_recommendation(
        destination = trip.destination,
        days        = trip.days,
        budget      = trip.budget,
        category    = trip.category,
    )

    # Save to database
    trip.ai_recommendation = recommendation
    db.commit()
    db.refresh(trip)

    return {
        "id":                trip.id,
        "destination":       trip.destination,
        "days":              trip.days,
        "budget":            trip.budget,
        "category":          trip.category,
        "ai_recommendation": trip.ai_recommendation,
    }
