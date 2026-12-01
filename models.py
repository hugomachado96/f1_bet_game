from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)


class Race(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    season = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    # Guardado em UTC; na lógica de negócio convertemos para Europe/Lisbon
    race_start_utc = db.Column(db.DateTime(timezone=True), nullable=False)

    # Resultados oficiais da corrida principal (pilotos)
    p1_official = db.Column(db.String(20), nullable=True)
    p5_official = db.Column(db.String(20), nullable=True)
    p10_official = db.Column(db.String(20), nullable=True)
    last_classified_official = db.Column(db.String(20), nullable=True)


class Bet(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    race_id = db.Column(db.Integer, db.ForeignKey("race.id"), nullable=False)

    p1_pick = db.Column(db.String(20), nullable=False)
    p5_pick = db.Column(db.String(20), nullable=False)
    p10_pick = db.Column(db.String(20), nullable=False)
    last_classified_pick = db.Column(db.String(20), nullable=False)

    submitted_at_utc = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    is_late = db.Column(db.Boolean, default=False, nullable=False)
    penalty_applied = db.Column(db.Integer, default=0, nullable=False)
    net_points = db.Column(db.Integer, nullable=True)

    __table_args__ = (db.UniqueConstraint("user_id", "race_id", name="uq_user_race"),)
