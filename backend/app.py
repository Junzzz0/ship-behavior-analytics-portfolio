import os
from datetime import datetime
from functools import wraps

import bcrypt
from flask import Flask, current_app, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    get_jwt,
    jwt_required,
    decode_token,
)
from flask_socketio import SocketIO, join_room
from dotenv import load_dotenv

# 加载 .env 文件中的环境变量
load_dotenv()

from .models import (
    db,
    Ship,
    TrajectoryPoint,
    Alert,
    User,
    ChatMessage,
    Company,
)
from .config import DevConfig, BaseConfig, TestConfig
from .ai_service import get_ai_service
from .cli import create_demo_user

FRONTEND_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
PORT = int(os.getenv("PORT", 5000))
SOCKET_ORIGINS = FRONTEND_ORIGINS + [f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"]
socketio = SocketIO(cors_allowed_origins=SOCKET_ORIGINS)
OPERATIONS_ROOM = "operations"


# WebSocket 事件处理
@socketio.on('connect')
def handle_connect(auth):
    """处理 WebSocket 连接，验证 JWT token"""
    token = auth.get("token") if isinstance(auth, dict) else None
    if not isinstance(token, str) or not token:
        return False
    try:
        claims = decode_token(token)
    except Exception:
        return False
    if claims.get("type") != "access":
        return False
    role = claims.get("role")
    if role in {"admin", "supervisor"}:
        join_room(OPERATIONS_ROOM)
        return True
    company_id = claims.get("company_id")
    if role == "company" and company_id:
        join_room(f"company:{company_id}")
        return True
    return False


def create_app():
    env = os.getenv("APP_ENV", "local")
    config_cls = {"dev": DevConfig, "test": TestConfig}.get(env, BaseConfig)

    app = Flask(__name__)
    app.config.from_object(config_cls)

    if not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("Set DATABASE_URL in your local .env before running the app.")
    CORS(app, resources={r"/api/*": {"origins": FRONTEND_ORIGINS}})

    db.init_app(app)
    socketio.init_app(app, message_queue=os.getenv("REDIS_URL"), async_mode="threading")
    jwt = JWTManager(app)

    # JWT 错误处理器
    @jwt.invalid_token_loader
    def invalid_token_callback(error_string):
        return jsonify({"msg": f"无效的 Token: {error_string}"}), 422

    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({"msg": "Token 已过期，请重新登录"}), 401

    @jwt.unauthorized_loader
    def unauthorized_callback(error_string):
        return jsonify({"msg": f"未提供 Token 或 Token 无效: {error_string}"}), 401

    @jwt.revoked_token_loader
    def revoked_token_callback(jwt_header, jwt_payload):
        return jsonify({"msg": "Token 已被撤销"}), 401

    register_routes(app)
    app.cli.add_command(create_demo_user)
    return app


def register_routes(app: Flask) -> None:
    @app.route("/api/auth/login", methods=["POST"])
    def login():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"msg": "请提供 JSON 登录信息"}), 400
        username = body.get("username")
        password = body.get("password")
        if not isinstance(username, str) or not isinstance(password, str) or not username or not password:
            return jsonify({"msg": "用户名或密码缺失"}), 400
        encoded = password.encode("utf-8")
        if len(encoded) > 72:
            return jsonify({"msg": "密码过长"}), 400

        try:
            user = User.query.filter_by(username=username).first()
        except Exception as exc:
            app.logger.error("Login database query failed (%s)", type(exc).__name__)
            return jsonify({"msg": "数据库连接错误，请检查后端日志"}), 500

        if not user or not bcrypt.checkpw(encoded, user.password_hash.encode()):
            return jsonify({"msg": "用户名或密码错误"}), 401

        role_name = user.role.role_name if user.role else None
        claims = {"role": role_name, "company_id": user.company_id}
        # Flask-JWT-Extended 要求 identity 必须是字符串
        token = create_access_token(identity=str(user.user_id), additional_claims=claims)
        return jsonify({"token": token, "role": role_name, "company_id": user.company_id})

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok", "message": "ship-behavior backend ready"})

    @app.route("/api/ships", methods=["GET"])
    @role_required(["admin", "supervisor", "company"])
    def list_ships():
        claims = get_jwt()
        query = Ship.query
        company_id = request.args.get("company_id", type=int)
        ship_type = request.args.get("ship_type")
        status = request.args.get("status")
        limit = min(request.args.get("limit", 50, type=int), 200)
        offset = request.args.get("offset", 0, type=int)

        if claims.get("role") == "company":
            company_id = claims.get("company_id") or company_id
        if company_id:
            query = query.filter(Ship.company_id == company_id)
        if ship_type:
            query = query.filter(Ship.ship_type == ship_type)
        if status:
            query = query.filter(Ship.status == status)

        items = query.order_by(Ship.mmsi).offset(offset).limit(limit).all()
        data = [serialize_ship(s) for s in items]
        return jsonify({"total": query.count(), "items": data})

    @app.route("/api/ships/<int:mmsi>", methods=["GET"])
    @role_required(["admin", "supervisor", "company"])
    def ship_detail(mmsi: int):
        claims = get_jwt()
        ship = Ship.query.filter_by(mmsi=mmsi).first_or_404()
        if claims.get("role") == "company" and ship.company_id != claims.get("company_id"):
            return jsonify({"msg": "权限不足"}), 403
        return jsonify(serialize_ship(ship))

    @app.route("/api/trajectory/<int:mmsi>", methods=["GET"])
    @role_required(["admin", "supervisor", "company"])
    def trajectory_by_ship(mmsi: int):
        claims = get_jwt()
        start_time = parse_time(request.args.get("start_time"))
        end_time = parse_time(request.args.get("end_time"))
        limit = min(request.args.get("limit", 500, type=int), 2000)

        if claims.get("role") == "company":
            ship = Ship.query.filter_by(mmsi=mmsi).first()
            if not ship or ship.company_id != claims.get("company_id"):
                return jsonify({"msg": "权限不足"}), 403

        query = TrajectoryPoint.query.filter(TrajectoryPoint.mmsi == mmsi)
        if start_time:
            query = query.filter(TrajectoryPoint.timestamp >= start_time)
        if end_time:
            query = query.filter(TrajectoryPoint.timestamp < end_time)

        points = (
            query.order_by(TrajectoryPoint.timestamp.asc())
            .limit(limit)
            .all()
        )
        data = [serialize_traj(p) for p in points]
        return jsonify({"mmsi": mmsi, "count": len(data), "points": data})

    @app.route("/api/alerts", methods=["GET"])
    @role_required(["admin", "supervisor", "company"])
    def list_alerts():
        claims = get_jwt()
        query = Alert.query
        mmsi = request.args.get("mmsi", type=int)
        status = request.args.get("status")
        alert_type = request.args.get("alert_type")
        limit = min(request.args.get("limit", 100, type=int), 500)
        offset = request.args.get("offset", 0, type=int)

        if claims.get("role") == "company":
            company_mmsi = [s.mmsi for s in Ship.query.filter_by(company_id=claims.get("company_id")).all()]
            query = query.filter(Alert.mmsi.in_(company_mmsi))
        if mmsi:
            query = query.filter(Alert.mmsi == mmsi)
        if status:
            query = query.filter(Alert.status == status)
        if alert_type:
            query = query.filter(Alert.alert_type == alert_type)

        items = (
            query.order_by(Alert.alert_time.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        data = [serialize_alert(a) for a in items]
        return jsonify({"total": query.count(), "items": data})

    @app.route("/api/realtime/push", methods=["POST"])
    @role_required(["admin", "supervisor"])
    def push_realtime():
        payload = request.get_json(silent=True)
        mmsi = payload.get("mmsi") if isinstance(payload, dict) else None
        if type(mmsi) is not int or not 100_000_000 <= mmsi <= 999_999_999:
            return jsonify({"msg": "mmsi 必须为九位整数"}), 400
        ship = db.session.get(Ship, mmsi)
        if ship is None:
            return jsonify({"msg": "船舶不存在"}), 404
        socketio.emit("location_update", payload, to=OPERATIONS_ROOM)
        if ship.company_id is not None:
            socketio.emit("location_update", payload, to=f"company:{ship.company_id}")
        return jsonify({"ok": True})

    @app.route("/api/chat/ask", methods=["POST"])
    @role_required(["admin", "supervisor", "company"])
    def chat_ask():
        """AI 智能问答接口"""
        claims = get_jwt()
        user_id = int(claims.get("sub"))
        user_role = claims.get("role", "company")
        company_id = claims.get("company_id")

        body = request.get_json() or {}
        user_message = body.get("message", "").strip()

        if not user_message:
            return jsonify({"msg": "消息内容不能为空"}), 400

        # 获取对话历史（可选）
        conversation_history = body.get("conversation_history", [])

        try:
            # 获取用户信息
            user = User.query.get(user_id)
            company_name = user.company.company_name if user and user.company else None

            # 构建上下文数据
            context_data = _build_context_data(user_role, company_id)

            # 调用 AI 服务
            ai_service = get_ai_service()
            result = ai_service.ask(
                user_message=user_message,
                user_role=user_role,
                company_name=company_name,
                conversation_history=conversation_history,
                context_data=context_data
            )

            if not result["success"]:
                return jsonify({"msg": result.get("error", "AI 服务错误")}), 500

            # 保存对话记录到数据库
            user_msg = ChatMessage(user_id=user_id, role="user", content=user_message)
            assistant_msg = ChatMessage(user_id=user_id, role="assistant", content=result["reply"])
            db.session.add(user_msg)
            db.session.add(assistant_msg)
            db.session.commit()

            return jsonify({
                "success": True,
                "reply": result["reply"],
                "usage": result.get("usage", {})
            })

        except Exception as exc:
            app.logger.error("Chat request failed (%s)", type(exc).__name__)
            db.session.rollback()
            return jsonify({"msg": "AI 服务暂时不可用"}), 500

    @app.route("/api/chat/history", methods=["GET"])
    @role_required(["admin", "supervisor", "company"])
    def chat_history():
        """获取对话历史"""
        claims = get_jwt()
        user_id = int(claims.get("sub"))
        limit = min(request.args.get("limit", 20, type=int), 100)

        try:
            messages = (
                ChatMessage.query
                .filter_by(user_id=user_id)
                .order_by(ChatMessage.timestamp.desc())
                .limit(limit)
                .all()
            )

            data = [
                {
                    "message_id": msg.message_id,
                    "role": msg.role,
                    "content": msg.content,
                    "timestamp": msg.timestamp.isoformat() if msg.timestamp else None
                }
                for msg in reversed(messages)  # 反转顺序，从旧到新
            ]

            return jsonify({"success": True, "messages": data})

        except Exception as exc:
            app.logger.error("Chat history lookup failed (%s)", type(exc).__name__)
            return jsonify({"msg": "无法获取对话历史"}), 500


def _build_context_data(user_role: str, company_id: int = None) -> dict:
    """构建上下文数据，用于增强 AI 回答准确性"""
    context = {}

    try:
        # 船舶统计
        ship_query = Ship.query
        if user_role == "company" and company_id:
            ship_query = ship_query.filter_by(company_id=company_id)

        total_ships = ship_query.count()
        context["船舶总数"] = total_ships

        # 告警统计
        alert_query = Alert.query
        if user_role == "company" and company_id:
            company_mmsi = [s.mmsi for s in Ship.query.filter_by(company_id=company_id).all()]
            alert_query = alert_query.filter(Alert.mmsi.in_(company_mmsi))

        pending_alerts = alert_query.filter_by(status="未处理").count()
        context["未处理告警数"] = pending_alerts

        # 告警类型分布
        alert_types = (
            alert_query.with_entities(Alert.alert_type, db.func.count(Alert.alert_id))
            .group_by(Alert.alert_type)
            .limit(10)
            .all()
        )
        if alert_types:
            context["告警类型分布"] = [f"{atype}: {count}条" for atype, count in alert_types]

    except Exception as exc:
        current_app.logger.error("Chat context lookup failed (%s)", type(exc).__name__)
        context["错误"] = "无法获取部分上下文数据"

    return context



def parse_time(value: str):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def safe_float(val):
    return float(val) if val is not None else None


def serialize_ship(ship: Ship):
    return {
        "mmsi": ship.mmsi,
        "imo_number": ship.imo_number,
        "ship_name": ship.ship_name,
        "ship_type": ship.ship_type,
        "length": safe_float(ship.length),
        "width": safe_float(ship.width),
        "draught": safe_float(ship.draught),
        "company_id": ship.company_id,
        "flag_country": ship.flag_country,
        "status": ship.status,
    }


def serialize_traj(point: TrajectoryPoint):
    return {
        "point_id": point.point_id,
        "timestamp": point.timestamp.isoformat() if point.timestamp else None,
        "longitude": safe_float(point.longitude),
        "latitude": safe_float(point.latitude),
        "speed": safe_float(point.speed),
        "course": safe_float(point.course),
        "heading": safe_float(point.heading),
        "nav_status": point.nav_status,
    }


def serialize_alert(alert: Alert):
    return {
        "alert_id": alert.alert_id,
        "mmsi": alert.mmsi,
        "alert_type": alert.alert_type,
        "alert_time": alert.alert_time.isoformat() if alert.alert_time else None,
        "severity": alert.severity,
        "status": alert.status,
        "description": alert.description,
    }

def role_required(roles):
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            claims = get_jwt()
            role = claims.get("role")
            if role not in roles and "*" not in roles:
                return jsonify({"msg": "权限不足"}), 403
            if role == "company" and not claims.get("company_id"):
                return jsonify({"msg": "缺少公司权限"}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


app = create_app()


if __name__ == "__main__":
    socketio.run(app, host="127.0.0.1", port=PORT, debug=app.debug)
