from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint


db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)

    bets = db.relationship("Bet", back_populates="user", cascade="all, delete-orphan")


class Race(db.Model):
    __tablename__ = "races"

    id = db.Column(db.Integer, primary_key=True)
    season = db.Column(db.Integer, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    # Stored as UTC; callers should supply timezone-aware UTC datetimes.
    race_start_utc = db.Column(db.DateTime(timezone=True), nullable=False, index=True)

    p1_official = db.Column(db.String(8), nullable=True)
    p5_official = db.Column(db.String(8), nullable=True)
    p10_official = db.Column(db.String(8), nullable=True)
    last_classified_official = db.Column(db.String(8), nullable=True)

    bets = db.relationship("Bet", back_populates="race", cascade="all, delete-orphan")


class Bet(db.Model):
    __tablename__ = "bets"
    __table_args__ = (
        UniqueConstraint("user_id", "race_id", name="uq_bet_user_race"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    race_id = db.Column(db.Integer, db.ForeignKey("races.id"), nullable=False, index=True)

    p1_pick = db.Column(db.String(8), nullable=False)
    p5_pick = db.Column(db.String(8), nullable=False)
    p10_pick = db.Column(db.String(8), nullable=False)
    last_classified_pick = db.Column(db.String(8), nullable=False)

    # Stored as UTC; SQLite may return naive datetimes, which scoring.py handles.
    submitted_at_utc = db.Column(db.DateTime(timezone=True), nullable=False)
    is_late = db.Column(db.Boolean, nullable=False, default=False)
    penalty_applied = db.Column(db.Integer, nullable=False, default=0)
    net_points = db.Column(db.Integer, nullable=True)

    user = db.relationship("User", back_populates="bets")
    race = db.relationship("Race", back_populates="bets")
