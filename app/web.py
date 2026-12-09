"""HTTP boundary; recommendation generation never records a meal."""
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
import os
import secrets
import sqlite3
import time
from threading import BoundedSemaphore
from zoneinfo import ZoneInfo

from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException

from .custom_menus import register_catalog
from .llm import LLMConfig, menu_attributes, recommend
from .rules import Meal, SLOTS, rank_menus
from .store import Store


def create_app(config=None):
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config.update(DATA_DIR=os.getenv("DATA_DIR", "data"), SECRET_KEY=os.getenv("SECRET_KEY"),
                      VERSION=os.getenv("APP_VERSION", "dev"), MAX_CONTENT_LENGTH=32768,
                      SESSION_COOKIE_NAME=os.getenv("SESSION_COOKIE_NAME", "meal_session"), SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE") == "1",
                      PERMANENT_SESSION_LIFETIME=timedelta(days=365),
                      TODAY=lambda: datetime.now(ZoneInfo("Asia/Seoul")).date(), LLM_ENABLED=True,
                      LLM_HOURLY_BUDGET=int(os.getenv("LLM_HOURLY_BUDGET", "30")))
    app.config.update(config or {})
    configured_llm = LLMConfig.from_env(app.config.get("ENV_FILE", Path(__file__).resolve().parents[1] / ".env"))
    directory = Path(app.config["DATA_DIR"])
    directory.mkdir(parents=True, exist_ok=True)
    if not app.config["SECRET_KEY"]:
        key_path = directory / ".session-key"
        if not key_path.exists():
            try:
                with key_path.open("x", encoding="ascii") as f:
                    f.write(secrets.token_hex(32))
            except FileExistsError:
                pass
        app.config["SECRET_KEY"] = key_path.read_text(encoding="ascii").strip()
    store = Store(directory)
    llm_slots = BoundedSemaphore(2)
    app.extensions["store"] = store

    def llm_config():
        if not app.config["LLM_ENABLED"]:
            return LLMConfig()
        if "LLM_CONFIG" in app.config:
            return app.config["LLM_CONFIG"]
        return configured_llm

    library = register_catalog(app, store, llm_config, llm_slots)

    def catalog():
        return library.catalog(session["owner"])

    def lookup():
        return {m.id: m for m in catalog()}

    @app.before_request
    def identity_and_csrf():
        if request.path == "/health" or request.path.startswith("/static/"):
            return
        if "owner" not in session:
            session["owner"] = secrets.token_urlsafe(24)
            session["csrf"] = secrets.token_urlsafe(24)
            session.permanent = True
        if request.method in ("POST", "PUT", "DELETE", "PATCH"):
            if not secrets.compare_digest(request.headers.get("X-CSRF-Token", "").encode("utf-8"), session["csrf"].encode("ascii")):
                return jsonify(error="화면을 새로고침한 뒤 다시 시도해 주세요."), 403
        if request.path.startswith("/api/"):
            lock = library.owner_lock(session["owner"])
            if not lock.acquire(blocking=False):
                return jsonify(error="이 브라우저의 다른 요청을 처리 중이에요. 잠시 후 다시 시도해 주세요."), 409
            g.catalog_lock = lock

    @app.teardown_request
    def release_catalog_lock(error):
        lock = g.pop("catalog_lock", None)
        if lock is not None:
            lock.release()

    @app.after_request
    def secure_headers(response):
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(ValueError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error="요청을 처리할 수 없습니다.", status=error.code), error.code

    def body():
        obj = request.get_json(silent=True)
        if not isinstance(obj, dict):
            raise ValueError("올바른 입력값을 보내 주세요.")
        return obj

    def day_value(value):
        if not isinstance(value, str):
            raise ValueError("날짜를 선택해 주세요.")
        try:
            day = date.fromisoformat(value)
        except ValueError:
            raise ValueError("올바른 날짜를 선택해 주세요.") from None
        if day.isoformat() != value or not 2000 <= day.year <= 2100:
            raise ValueError("올바른 날짜를 선택해 주세요.")
        return day

    def slot_value(value):
        if not isinstance(value, str) or value not in SLOTS:
            raise ValueError("아침·점심·저녁 중 선택해 주세요.")
        return value

    def menu_value(value):
        if not isinstance(value, str) or value not in lookup():
            raise ValueError("목록에 있는 메뉴를 선택해 주세요.")
        return value

    def records(day):
        return store.records(session["owner"], (day - timedelta(days=7)).isoformat(), day.isoformat())

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/state")
    def state():
        today = app.config["TODAY"]()
        day = day_value(request.args.get("date", today.isoformat()))
        conf = llm_config()
        return jsonify(today=today.isoformat(), selected_date=day.isoformat(), catalog=[asdict(m) for m in catalog()],
                       meals=records(day), excluded=store.excluded(session["owner"]), csrf_token=session["csrf"],
                       llm_configured=bool(conf.api_key and conf.base_url and conf.model), metrics=store.metrics(session["owner"]),
                       menu_progress=library.progress(session["owner"]))

    @app.post("/api/meals")
    def save_meal():
        obj = body()
        day = day_value(obj.get("date"))
        if day > app.config["TODAY"]():
            raise ValueError("아직 먹지 않은 미래의 식사는 기록할 수 없어요.")
        store.save_meal(session["owner"], day.isoformat(), slot_value(obj.get("slot")), menu_value(obj.get("menu_id")))
        return jsonify(ok=True)

    @app.delete("/api/meals/<int:record_id>")
    def delete_meal(record_id):
        if not store.delete_meal(session["owner"], record_id):
            return jsonify(error="기록을 찾을 수 없어요."), 404
        return jsonify(ok=True)

    @app.patch("/api/meals/<int:record_id>")
    def edit_meal(record_id):
        obj = body()
        day = day_value(obj.get("date"))
        if day > app.config["TODAY"]():
            raise ValueError("미래 식사는 기록할 수 없어요.")
        try:
            updated = store.edit_meal(session["owner"], record_id, day.isoformat(),
                                      slot_value(obj.get("slot")), menu_value(obj.get("menu_id")))
        except sqlite3.IntegrityError:
            return jsonify(error="옮기려는 날짜·끼니에 이미 기록이 있어요. 해당 기록을 먼저 수정하거나 삭제해 주세요."), 409
        if not updated:
            return jsonify(error="기록을 찾을 수 없어요."), 404
        return jsonify(ok=True)

    @app.put("/api/exclusions/<menu_id>")
    def exclusion(menu_id):
        mid = menu_value(menu_id)
        value = body().get("excluded")
        if not isinstance(value, bool):
            raise ValueError("제외 여부는 true 또는 false여야 합니다.")
        store.set_excluded(session["owner"], mid, value)
        return jsonify(ok=True)

    @app.post("/api/recommendations")
    def recommendations():
        obj = body()
        day, slot = day_value(obj.get("date")), slot_value(obj.get("slot"))
        refresh = obj.get("refresh", 0)
        if type(refresh) is not int or not 0 <= refresh <= 100000:
            raise ValueError("다시 추천 값을 확인해 주세요.")
        rows = records(day)
        meals = [Meal(r["menu_id"], date.fromisoformat(r["date"]), r["slot"]) for r in rows]
        menus = catalog()
        by_id = {m.id: m for m in menus}
        ranked = rank_menus(menus, set(store.excluded(session["owner"])), meals, day, slot)
        pool = ranked[:9]
        if pool:
            offset = (refresh * 3) % len(pool)
            pool = pool[offset:] + pool[:offset]
        context = {"date": day.isoformat(), "slot": slot, "previous_meals": [
            by_id[r.menu_id].name for r in meals if r.day == day and r.menu_id in by_id and SLOTS.index(r.slot) < SLOTS.index(slot)],
            "meal_history": [{"date": r.day.isoformat(), "slot": r.slot, "name": by_id[r.menu_id].name,
                              "attributes": menu_attributes(by_id[r.menu_id])} for r in meals
                             if r.menu_id in by_id and (r.day < day or
                                 (r.day == day and SLOTS.index(r.slot) < SLOTS.index(slot)))]}
        acquired = llm_slots.acquire(blocking=False)
        try:
            conf = llm_config() if acquired else LLMConfig()
            result = recommend(pool, context, conf, app.config.get("LLM_TRANSPORT"),
                               budget=lambda: store.take_llm_slot(time.time(), app.config["LLM_HOURLY_BUDGET"]))
            if not acquired and result["mode"] == "fallback":
                result["reason"] = "busy"
        finally:
            if acquired:
                llm_slots.release()
        lookup = {r.menu.id: r for r in ranked}
        result["items"] = [dict(item, menu=asdict(lookup[item["menu_id"]].menu))
                           for item in result["items"]]
        store.add_metrics(session["owner"], result["metrics"])
        result["eligible_count"] = len(ranked)
        return jsonify(result)

    @app.get("/health")
    def health():
        try:
            healthy = store.healthy()
        except Exception:
            healthy = False
        conf = llm_config()
        return jsonify(status="ok" if healthy else "error", db="ok" if healthy else "error",
                       llm="configured" if conf.api_key and conf.base_url and conf.model else "fallback",
                       version=app.config["VERSION"]), 200 if healthy else 503

    return app
