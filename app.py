import os
from datetime import datetime, timezone
from functools import wraps
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from models import Bet, Race, User, db
from scoring import (
    calculate_raw_points,
    compute_late_penalties_for_season,
    is_revealed,
    is_submission_late,
    now_lisbon,
    race_day_midnight_lisbon,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "postgresql://neondb_owner:npg_UlyQG78vuqFh@ep-patient-resonance-bj7k0ajh-pooler.c-3.eu-west-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require")

database_url = os.environ.get("DATABASE_URL", "sqlite:///f1_bets.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

with app.app_context():
    db.create_all()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Autenticação obrigatória."}), 401
            return redirect(url_for("login_page"))
        return fn(*args, **kwargs)

    return wrapper


def current_user() -> User | None:
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


def season_standings(season: int) -> list[dict]:
    users = User.query.order_by(User.username.asc()).all()
    table = []
    for u in users:
        bets = (
            Bet.query.join(Race)
            .filter(Bet.user_id == u.id, Race.season == season)
            .all()
        )
        total_points = sum(b.net_points for b in bets if b.net_points is not None)
        late_count = sum(1 for b in bets if b.is_late)
        table.append({
            "user_id": u.id,
            "username": u.username,
            "points": total_points,
            "late_count": late_count,
        })
    table.sort(key=lambda row: (-row["points"], row["late_count"], row["username"]))
    return table


def recalculate_user_season(user_id: int, season: int) -> None:
    user_bets = (
        Bet.query.join(Race)
        .filter(Bet.user_id == user_id, Race.season == season)
        .order_by(Race.race_start_utc.asc(), Bet.submitted_at_utc.asc())
        .all()
    )
    compute_late_penalties_for_season(user_bets)
    for b in user_bets:
        race = db.session.get(Race, b.race_id)
        if race and all([
            race.p1_official,
            race.p5_official,
            race.p10_official,
            race.last_classified_official,
        ]):
            raw = calculate_raw_points(b, race)
            b.net_points = raw + b.penalty_applied
        else:
            b.net_points = None


# --- Rotas Web (Browser / Telemóvel) ---

LOGIN_HTML = """
<!doctype html>
<html lang="pt">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>F1 Duello — Login</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 420px; margin: 3rem auto; padding: 0 1rem; background: #111317; color: #f3f4f6; }
    .card { background: #1b1f27; padding: 1.5rem; border-radius: 12px; }
    input, button { width: 100%; padding: 0.7rem; margin-top: 0.5rem; border-radius: 8px; border: 1px solid #333a48; box-sizing: border-box; }
    input { background: #111317; color: #fff; }
    button { background: #e10600; color: #fff; font-weight: 700; border: none; cursor: pointer; margin-top: 1rem; }
    .err { color: #ff6b6b; margin-top: 0.5rem; }
  </style>
</head>
<body>
  <div class="card">
    <h2>F1 Duello</h2>
    <p>Hora atual em Lisboa: <strong>{{ now_str }}</strong></p>
    <form method="post">
      <label>Utilizador</label>
      <input name="username" required autofocus>
      <label style="display:block; margin-top:0.8rem;">Password</label>
      <input type="password" name="password" required>
      <button type="submit">Entrar</button>
      {% if error %}<div class="err">{{ error }}</div>{% endif %}
    </form>
  </div>
</body>
</html>
"""

HOME_HTML = """
<!doctype html>
<html lang="pt">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>F1 Duello</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 780px; margin: 2rem auto; padding: 0 1rem; background: #111317; color: #f3f4f6; }
    .top { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; }
    .card { background: #1b1f27; padding: 1.25rem; border-radius: 12px; margin-top: 1rem; }
    table { width: 100%; border-collapse: collapse; margin-top: 0.5rem; }
    th, td { text-align: left; padding: 0.6rem; border-bottom: 1px solid #2b313e; }
    input, select, button { padding: 0.6rem; border-radius: 8px; border: 1px solid #333a48; background: #111317; color: #fff; }
    button { background: #e10600; border: none; font-weight: 700; cursor: pointer; }
    a { color: #93c5fd; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.75rem; margin-top: 0.75rem; }
    .badge-late { color: #fbbf24; font-weight: 600; }
    .badge-ok { color: #34d399; font-weight: 600; }
  </style>
</head>
<body>
  <div class="top">
    <div>
      <h2>F1 Duello — Época {{ season }}</h2>
      <small>Sessão: <strong>{{ user.username }}</strong> · Lisboa: <strong>{{ now_str }}</strong></small>
    </div>
    <div><a href="{{ url_for('logout') }}">Sair</a></div>
  </div>

  <div class="card">
    <h3>Classificação Anual</h3>
    <table>
      <thead><tr><th>Jogador</th><th>Pontos</th><th>Atrasos na época</th></tr></thead>
      <tbody>
        {% for row in standings %}
        <tr>
          <td>{{ row.username }}</td>
          <td><strong>{{ row.points }}</strong></td>
          <td>{{ row.late_count }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </div>

  {% if race %}
  <div class="card">
    <h3>Grande Prémio: {{ race.name }}</h3>
    <p>Limite sem penalização: <strong>{{ deadline_str }}</strong> (Europe/Lisbon)</p>
    <p>Estado da revelação:
      {% if revealed %}
        <span class="badge-ok">Reveladas (após 00:00)</span>
      {% else %}
        <span class="badge-late">Ocultas até às 00:00 do dia da corrida</span>
      {% endif %}
    </p>

    <form method="post" action="{{ url_for('web_submit_bet', race_id=race.id) }}">
      <div class="grid">
        <div><label>1.º Lugar (5 pts)</label><br><input name="p1" value="{{ my_bet.p1_pick if my_bet else '' }}" placeholder="ex: VER" required></div>
        <div><label>5.º Lugar (3 pts)</label><br><input name="p5" value="{{ my_bet.p5_pick if my_bet else '' }}" placeholder="ex: RUS" required></div>
        <div><label>10.º Lugar (2 pts)</label><br><input name="p10" value="{{ my_bet.p10_pick if my_bet else '' }}" placeholder="ex: ALB" required></div>
        <div><label>Último Class. (1 pt)</label><br><input name="last_classified" value="{{ my_bet.last_classified_pick if my_bet else '' }}" placeholder="ex: BOT" required></div>
      </div>
      <div style="margin-top: 1rem;">
        <button type="submit">{{ "Atualizar aposta" if my_bet else "Submeter aposta" }}</button>
      </div>
    </form>

    {% if my_bet %}
    <p style="margin-top:0.8rem;">
      A tua última submissão: <strong>{{ my_bet.submitted_at_utc.strftime('%Y-%m-%d %H:%M UTC') }}</strong> ·
      {% if my_bet.is_late %}
        <span class="badge-late">Fora de prazo (penalização: {{ my_bet.penalty_applied }} pts)</span>
      {% else %}
        <span class="badge-ok">Dentro do prazo</span>
      {% endif %}
    </p>
    {% endif %}

    <h4 style="margin-top:1.2rem;">Apostas do GP</h4>
    <table>
      <thead><tr><th>Jogador</th><th>P1</th><th>P5</th><th>P10</th><th>Último</th><th>Penalização</th><th>Pontos GP</th></tr></thead>
      <tbody>
        {% for b in race_bets %}
        {% set can_see = revealed or (b.user_id == user.id) %}
        <tr>
          <td>{{ users_map[b.user_id].username }}</td>
          <td>{{ b.p1_pick if can_see else "🔒" }}</td>
          <td>{{ b.p5_pick if can_see else "🔒" }}</td>
          <td>{{ b.p10_pick if can_see else "🔒" }}</td>
          <td>{{ b.last_classified_pick if can_see else "🔒" }}</td>
          <td>{{ b.penalty_applied }}</td>
          <td>{{ b.net_points if (revealed and b.net_points is not none) else "-" }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </div>
  {% else %}
  <div class="card"><p>Ainda não existem corridas registadas na base de dados.</p></div>
  {% endif %}
</body>
</html>
"""


@app.route("/login", methods=["GET", "POST"])
def login_page():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.password_hash and check_password_hash(user.password_hash, password):
            session["user_id"] = user.id
            return redirect(url_for("index"))
        error = "Credenciais inválidas."
    return render_template_string(
        LOGIN_HTML,
        error=error,
        now_str=now_lisbon().strftime("%Y-%m-%d %H:%M:%S"),
    )


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login_page"))


@app.get("/")
@login_required
def index():
    user = current_user()
    now_l = now_lisbon()
    season = now_l.year

    race = (
        Race.query.filter(Race.season == season)
        .order_by(Race.race_start_utc.asc())
        .first()
    )
    upcoming = (
        Race.query.filter(Race.season == season, Race.race_start_utc >= datetime.now(timezone.utc))
        .order_by(Race.race_start_utc.asc())
        .first()
    )
    if upcoming:
        race = upcoming
    else:
        last_race = (
            Race.query.filter(Race.season == season)
            .order_by(Race.race_start_utc.desc())
            .first()
        )
        if last_race:
            race = last_race

    my_bet = None
    race_bets = []
    revealed = False
    deadline_str = ""
    if race:
        my_bet = Bet.query.filter_by(user_id=user.id, race_id=race.id).first()
        race_bets = Bet.query.filter_by(race_id=race.id).all()
        revealed = is_revealed(race, now_l)
        midnight_l = race_day_midnight_lisbon(race)
        deadline_str = midnight_l.strftime("%Y-%m-%d 00:00 (limite real até 23:59 da véspera)")

    users_map = {u.id: u for u in User.query.all()}
    return render_template_string(
        HOME_HTML,
        user=user,
        season=season,
        now_str=now_l.strftime("%Y-%m-%d %H:%M:%S"),
        standings=season_standings(season),
        race=race,
        my_bet=my_bet,
        race_bets=race_bets,
        revealed=revealed,
        deadline_str=deadline_str,
        users_map=users_map,
    )


@app.post("/races/<int:race_id>/bet")
@login_required
def web_submit_bet(race_id: int):
    user = current_user()
    race = db.session.get(Race, race_id)
    if not race:
        return redirect(url_for("index"))

    submitted_utc = datetime.now(timezone.utc)
    late = is_submission_late(race, submitted_utc)

    bet = Bet.query.filter_by(user_id=user.id, race_id=race.id).first()
    if bet is None:
        bet = Bet(
            user_id=user.id,
            race_id=race.id,
            p1_pick=request.form["p1"].strip().upper(),
            p5_pick=request.form["p5"].strip().upper(),
            p10_pick=request.form["p10"].strip().upper(),
            last_classified_pick=request.form["last_classified"].strip().upper(),
            submitted_at_utc=submitted_utc,
            is_late=late,
        )
        db.session.add(bet)
    else:
        bet.p1_pick = request.form["p1"].strip().upper()
        bet.p5_pick = request.form["p5"].strip().upper()
        bet.p10_pick = request.form["p10"].strip().upper()
        bet.last_classified_pick = request.form["last_classified"].strip().upper()
        bet.submitted_at_utc = submitted_utc
        if late:
            bet.is_late = True

    db.session.flush()
    recalculate_user_season(user.id, race.season)
    db.session.commit()
    return redirect(url_for("index"))


# --- Rotas API JSON ---

@app.get("/api/races/<int:race_id>/bets")
@login_required
def api_get_race_bets(race_id: int):
    requester_id = session["user_id"]
    race = Race.query.get_or_404(race_id)
    revealed = is_revealed(race)
    bets = Bet.query.filter_by(race_id=race_id).all()

    payload = []
    for b in bets:
        can_see_picks = revealed or (requester_id == b.user_id)
        item = {
            "user_id": b.user_id,
            "submitted_at_utc": b.submitted_at_utc.isoformat(),
            "is_late": b.is_late,
            "penalty_applied": b.penalty_applied,
            "net_points": b.net_points if revealed else None,
        }
        if can_see_picks:
            item["picks"] = {
                "p1": b.p1_pick,
                "p5": b.p5_pick,
                "p10": b.p10_pick,
                "last_classified": b.last_classified_pick,
            }
        else:
            item["picks"] = None
            item["hidden_until_midnight_lisbon"] = True
        payload.append(item)

    return jsonify({"race_id": race.id, "revealed": revealed, "bets": payload})


@app.post("/api/races/<int:race_id>/settle")
@login_required
def api_settle_race(race_id: int):
    race = Race.query.get_or_404(race_id)
    bets = Bet.query.filter_by(race_id=race_id).all()
    user_ids = {b.user_id for b in bets}

    for uid in user_ids:
        recalculate_user_season(uid, race.season)

    db.session.commit()
    return jsonify({"status": "settled", "race_id": race.id})


# --- Utilitário CLI para criar os 2 jogadores ---

@app.cli.command("create-user")
def create_user_cmd():
    """Uso: flask --app app.py create-user"""
    import click

    username = click.prompt("Username")
    password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
    if User.query.filter_by(username=username).first():
        click.echo("Utilizador já existe.")
        return
    u = User(username=username, password_hash=generate_password_hash(password))
    db.session.add(u)
    db.session.commit()
    click.echo(f"Utilizador '{username}' criado.")


if __name__ == "__main__":
    app.run(debug=True)
